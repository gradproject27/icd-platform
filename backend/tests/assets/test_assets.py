"""P0-07: the asset register, which asset an event is about, CSV import, and the risk score."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.assets.matching import AssetIndex
from app.assets.profile import BusinessProfile, rate
from app.assets.schemas import Asset, AssetCreate, AssetIdentifier, Confirmation
from app.assets.store import (
    AssetExists,
    IdentifierTaken,
    StaleVersion,
    create_asset,
    get_asset,
    history,
    import_csv,
    index_for,
    list_assets,
    parse_csv,
    update_asset,
)
from app.contracts import Event, UserRole
from app.correlation import correlate, load_config, load_risk_config, score_incidents
from tests.conftest import profile_of

T = datetime(2026, 6, 1, tzinfo=UTC)
DAY = timedelta(days=1)
ROLE = UserRole.SYSTEM_ADMINISTRATOR


def asset(asset_id="a1", tier=3, protected=False, *identifiers, **extra):
    return Asset(
        asset_id=asset_id, owner="Owner", business_function="Billing", criticality_tier=tier,
        environment="production", protected=protected, identifiers=list(identifiers),
        version=1, created_at=T, updated_at=T, updated_by="u", **extra,
    )  # fmt: skip


def name(value, **times):
    return AssetIdentifier(kind="hostname", value=value, **times)


def ip(value, fixed=False, **times):
    return AssetIdentifier(kind="ip", value=value, fixed=fixed, **times)


# ---- matching --------------------------------------------------------------------------------


def test_host_names_match_without_case_or_final_dot():
    index = AssetIndex.build([asset("a1", 2, False, name("Web-01.Example.com."))])
    found = index.match("WEB-01.example.com", None, T)
    assert (found.status, found.asset_id, found.criticality_tier) == ("matched", "a1", 2)
    assert "host name" in found.explanation and "tier 2" in found.explanation


def test_only_a_fixed_address_identifies_an_asset():
    index = AssetIndex.build(
        [asset("fixed", 3, False, ip("10.0.0.5", True)), asset("dhcp", 4, False, ip("10.0.0.9"))]
    )
    assert index.match(None, "10.0.0.5", T).status == "matched"
    uncertain = index.match(None, "10.0.0.9", T)
    assert (uncertain.status, uncertain.asset_id) == ("uncertain", "dhcp")
    assert "not a fixed address" in uncertain.explanation
    # A host name that is an address is matched as one.
    assert index.match("10.0.0.5", None, T).asset_id == "fixed"


def test_an_identifier_counts_only_while_it_was_valid():
    index = AssetIndex.build(
        [
            asset("old", 1, True, ip("10.0.0.5", True, valid_to=T)),
            asset("new", 4, False, ip("10.0.0.5", True, valid_from=T)),
        ]
    )
    assert index.match(None, "10.0.0.5", T - DAY).asset_id == "old"
    assert index.match(None, "10.0.0.5", T).asset_id == "new"


def test_a_name_and_an_address_of_different_assets_pick_neither():
    index = AssetIndex.build(
        [asset("a", 4, False, name("web")), asset("b", 1, True, ip("10.0.0.5", True))]
    )
    found = index.match("web", "10.0.0.5", T)
    assert (found.status, found.asset_id, found.criticality_tier) == ("ambiguous", None, None)
    assert found.protected is True  # doubt is never less safe


def test_unknown_names_say_so():
    assert AssetIndex().match("web", None, T).explanation == "web is not in the asset register"


@pytest.mark.parametrize(
    "bad",
    [
        {"criticality_tier": 0},
        {"criticality_tier": 5},
        {"owner": "  "},
        {"identifiers": []},
        {"identifiers": [{"kind": "ip", "value": "10.0.0.999"}]},
        {"identifiers": [{"kind": "hostname", "value": "a b"}]},
        {"identifiers": [{"kind": "hostname", "value": "a"}, {"kind": "hostname", "value": "A."}]},
        {"identifiers": [{"kind": "hostname", "value": "a", "valid_from": T, "valid_to": T}]},
        {"environment": "moon"},
        {"unknown_field": 1},
    ],
)
def test_bad_values_are_refused(bad):
    good = dict(asset_id="a", owner="o", business_function="b", criticality_tier=1,
                environment="test", identifiers=[{"kind": "hostname", "value": "a"}])  # fmt: skip
    AssetCreate.model_validate(good)
    with pytest.raises(ValidationError):
        AssetCreate.model_validate(good | bad)


# ---- risk score ------------------------------------------------------------------------------

EVENTS = [
    Event.model_validate(e)
    for e in json.loads(
        (Path(__file__).resolve().parents[3] / "fixtures/correlation/events.json").read_text()
    )
]


def rated(a):
    """The asset with a profile of its tier that the Risk Owner has confirmed."""
    profile = BusinessProfile.model_validate(profile_of(a.criticality_tier))
    note = Confirmation(confirmed_by="o", confirmed_at=T, note="ok", rating=rate(profile))
    return a.model_copy(update={"profile": profile, "rating": note.rating, "confirmation": note,
                                "rating_status": "confirmed"})  # fmt: skip


def score_a(register):
    incidents = correlate(EVENTS, load_config(), T).incidents
    scored = score_incidents(incidents, EVENTS, T, load_risk_config(), register=register)
    return max(scored, key=lambda i: len(i.events)).risk


def test_only_a_confirmed_rating_sets_the_impact_and_it_is_explained():
    hosts = sorted({e.host for e in EVENTS if e.host})
    unknown = score_a(AssetIndex())
    assert unknown.impact == 0.8 and "asset_unknown" in unknown.flags
    # A tier without a confirmed rating is still assumed to be High.
    bare = score_a(AssetIndex.build([asset(h, 4, False, name(h)) for h in hosts]))
    assert bare.impact == 0.8 and "impact_unconfirmed" in bare.flags
    tier4 = score_a(AssetIndex.build([rated(asset(h, 4, False, name(h))) for h in hosts]))
    assert tier4.impact == 0.2 and not {"asset_unknown", "impact_unconfirmed"} & set(tier4.flags)
    assert "confirmed by the Risk Owner" in tier4.factors[1].reason
    # One critical host decides (high water mark).
    mixed = [rated(asset(h, 1 if h == "db-01" else 4, False, name(h))) for h in hosts]
    assert score_a(AssetIndex.build(mixed)).impact == 1.0
    assert tier4.likelihood == unknown.likelihood  # the register never touches the evidence


def test_an_uncertain_match_never_lowers_a_score():
    dynamic = AssetIndex.build(
        [asset(f"d{i}", 4, False, ip(str(e.dst_ip))) for i, e in enumerate(
            {e.dst_ip: e for e in EVENTS if e.dst_ip}.values())]
    )  # fmt: skip
    flows = [e.model_copy(update={"host": None}) for e in EVENTS]
    incidents = correlate(flows, load_config(), T).incidents
    plain = score_incidents(incidents, flows, T, load_risk_config())
    with_register = score_incidents(incidents, flows, T, load_risk_config(), register=dynamic)
    assert [i.risk.score for i in with_register] == [i.risk.score for i in plain]


# ---- stored ----------------------------------------------------------------------------------


@pytest.fixture
def db(register_asset):
    from app.db import get_engine

    with get_engine().begin() as connection:
        connection.execute(text("TRUNCATE audit_records CASCADE"))
    return get_engine()


def new(asset_id, *identifiers, tier=3):
    return AssetCreate(asset_id=asset_id, owner="Owner", business_function="Billing",
                       criticality_tier=tier, environment="production",
                       identifiers=list(identifiers))  # fmt: skip


def test_changes_are_versions_and_are_audited(db):
    create_asset(db, new("a1", name("web")), T, "ann", ROLE)
    with pytest.raises(AssetExists):
        create_asset(db, new("a1", name("other")), T, "ann", ROLE)
    changed = update_asset(db, "a1", new("a1", name("web"), tier=1), 1, T + DAY, "bob", ROLE)
    assert changed.version == 2
    with pytest.raises(StaleVersion):
        update_asset(db, "a1", new("a1", name("web"), tier=4), 1, T + DAY, "eve", ROLE)
    assert [(r.version, r.changed_by, r.asset["criticality_tier"]) for r in history(db, "a1")] == [
        (1, "ann", 3),
        (2, "bob", 1),
    ]
    with db.connect() as connection:
        audited = connection.execute(
            text("SELECT event_type, actor FROM audit_records ORDER BY seq")
        ).all()
    assert [tuple(r) for r in audited] == [("asset.created", "ann"), ("asset.updated", "bob")]
    with pytest.raises(DBAPIError, match="append-only"), db.begin() as connection:
        connection.execute(text("UPDATE asset_revisions SET changed_by = 'x'"))


def test_one_name_belongs_to_one_asset_at_a_time(db):
    create_asset(db, new("a1", ip("10.0.0.5", True)), T, "ann", ROLE)
    with pytest.raises(IdentifierTaken, match="a1"):
        create_asset(db, new("a2", ip("10.0.0.5")), T, "ann", ROLE)
    # Handed over: a1 ends, and a2 starts where a1 ended without being told.
    update_asset(db, "a1", new("a1", ip("10.0.0.5", True, valid_to=T)), 1, T, "ann", ROLE)
    taken_over = create_asset(db, new("a2", ip("10.0.0.5", True)), T + DAY, "ann", ROLE)
    assert taken_over.identifiers[0].valid_from == T
    from sqlalchemy.orm import Session

    with Session(db) as session:
        index = index_for(session, ["10.0.0.5", None])
    assert index.match(None, "10.0.0.5", T - DAY).asset_id == "a1"
    assert index.match(None, "10.0.0.5", T + DAY).asset_id == "a2"


def test_list_filters_and_counts(db):
    for i in range(5):
        create_asset(db, new(f"srv-{i}", name(f"host{i}"), tier=1 + i % 2), T, "ann", ROLE)
    items, total = list_assets(db, tier=1, limit=2)
    assert ([a.asset_id for a in items], total) == (["srv-0", "srv-2"], 3)
    assert [a.asset_id for a in list_assets(db, search="HOST4")[0]] == ["srv-4"]
    assert list_assets(db, search="%")[1] == 0  # a wildcard is only a character


HEADER = (
    "asset_id,owner,business_function,criticality_tier,environment,protected,"
    "hostnames,fixed_ips,dynamic_ips\n"
)


def load(db, body, now=T, **options):
    return import_csv(db, (HEADER + body).encode(), now, "ann", ROLE, **options)


def test_import_creates_updates_and_repeats_without_change(db):
    body = (
        "a1,Ann,Billing,1,production,yes,web;web.local,10.0.0.1,\na2,Bob,Mail,3,test,,,,10.0.0.2\n"
    )
    dry = load(db, body, dry_run=True)
    assert (dry.applied, dry.created) == (False, 2)
    assert list_assets(db)[1] == 0
    assert load(db, body).created == 2
    assert get_asset(db, "a1").protected is True
    again = load(db, body, T + DAY)
    assert (again.applied, again.unchanged, again.updated) == (True, 2, 0)
    # The address moves from a1 to a2 in one file.
    moved = load(
        db,
        "a2,Bob,Mail,3,test,,,10.0.0.1,10.0.0.2\na1,Ann,Billing,1,production,yes,web;web.local,,\n",
        T + DAY,
    )
    assert (moved.problems, moved.updated) == ([], 2)
    ended = [i for i in get_asset(db, "a1").identifiers if i.value == "10.0.0.1"]
    assert ended[0].valid_to == T + DAY


def test_an_import_with_one_bad_row_writes_nothing(db):
    result = load(db, "a1,Ann,Billing,1,production,,web,,\na2,Bob,Mail,9,production,,mail,,\n")
    assert (result.applied, result.created) == (False, 0)
    assert [(p.line, p.message[:16]) for p in result.problems] == [(3, "criticality_tier")]
    assert list_assets(db)[1] == 0
    clash = load(db, "a1,Ann,Billing,1,production,,web,,\na2,Bob,Mail,2,production,,web,,\n")
    assert clash.applied is False and clash.problems[0].line == 3
    assert list_assets(db)[1] == 0


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"asset_id,owner\na,b\n", "missing columns"),
        (HEADER.replace("owner", "=cmd()").encode(), "missing columns: owner; unknown columns"),
        (b"\xff\xfe\x00", "not UTF-8"),
        (HEADER.encode(), "no assets"),
        ((HEADER + "a1,Ann\n").encode(), "wrong number of cells"),
        ((HEADER + "=1+1,Ann,Billing,1,production,,web,,\n").encode(), "asset_id"),
        ((HEADER + "a1,A,B,1,production,maybe,web,,\n").encode(), "not yes or no"),
        ((HEADER + "a1,A,B,1,test,,w,,\na1,A,B,1,test,,v,,\n").encode(), "already on line 2"),
        pytest.param(b"x" * (2 * 1024 * 1024 + 1), "larger than 2 MB", id="over 2 MB"),
    ],
)  # fmt: skip
def test_unsafe_or_broken_files_are_refused(content, message):
    _, problems = parse_csv(content)
    assert message in problems[0].message
