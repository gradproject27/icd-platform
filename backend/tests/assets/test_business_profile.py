"""The business profile (risk update, step 2): the demo company, the rules, and the confirmation."""

import csv
import io
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.assets.profile import (
    BusinessProfile,
    Level,
    broken_dependencies,
    problems,
    rate,
    stopped_by,
)
from app.assets.store import get_asset, import_csv, parse_csv
from app.contracts import UserRole
from app.db import get_engine
from app.main import app

T = datetime(2026, 12, 30, tzinfo=UTC)
COMPANY = (Path(__file__).parents[3] / "fixtures/company/assets.csv").read_bytes()
ROWS = list(csv.DictReader(io.StringIO(COMPANY.decode())))


def profile(**changes):
    return BusinessProfile(
        **{
            "service": "Payments", "data_class": "internal", "integrity": "low",
            "catch_up_minutes": 15, "max_downtime_minutes": 1440, "copy_interval_minutes": 5,
        } | changes
    )  # fmt: skip


def company_csv(**changes):
    """The demo company with {asset_id: {column: value}} changed."""
    out = io.StringIO()
    writer = csv.DictWriter(out, ROWS[0].keys())
    writer.writeheader()
    writer.writerows(r | changes.get(r["asset_id"].replace("-", "_"), {}) for r in ROWS)
    return out.getvalue().encode()


# ---- the rules -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("minutes", "level"),
    [(60, "very_high"), (61, "high"), (240, "high"), (241, "moderate"), (1440, "moderate"),
     (1441, "low"), (4320, "low"), (4321, "very_low")],
)  # fmt: skip
def test_availability_follows_from_the_longest_downtime(minutes, level):
    assert rate(profile(max_downtime_minutes=minutes)).availability == level


def test_the_impact_is_the_highest_part_and_gives_the_tier():
    rated = rate(profile(data_class="customer_personal", integrity="low"))
    assert (rated.confidentiality, rated.availability) == (Level.VERY_HIGH, Level.MODERATE)
    assert (rated.impact, rated.tier) == (Level.VERY_HIGH, 1)
    lowest = rate(
        profile(data_class="synthetic", integrity="very_low", max_downtime_minutes=10_080)
    )
    assert (lowest.impact, lowest.tier) == (Level.VERY_LOW, 4)


def test_recovery_limits_are_two_separate_rules():
    ok = profile(max_downtime_minutes=60, copy_interval_minutes=5)
    assert problems(ok, 45, 5, 1) == []  # 45 + 15 = 60, exactly the limit
    assert "= 61 minutes, above the maximum downtime of 60" in problems(ok, 46, 5, 1)[0]
    assert "recovery point" in problems(ok, 45, 4, 1)[0]
    assert len(problems(ok, 46, 4, 2)) == 3  # also the wrong tier: nothing hides the others
    assert "needs a recovery time" in problems(ok, None, 5, 1)[0]


def test_dependencies():
    book = {
        "shop": profile(max_downtime_minutes=120, depends_on=["db", "gone", "bare", "shop"]),
        "db": profile(max_downtime_minutes=121),
        "bare": None,
        "app": profile(max_downtime_minutes=500, depends_on=["shop"]),
    }
    found = {needed: message for _, needed, message in broken_dependencies(book, ["shop"])}
    assert set(found) == {"db", "gone", "bare", "shop"}
    assert "may be down for 121" in found["db"]
    # A change of the asset that is needed is checked too, and other links are left alone.
    assert [n for _, n, _ in broken_dependencies(book, ["db"])] == ["db"]
    assert broken_dependencies(book, ["app"]) == []
    assert stopped_by(book)["db"] == ["app", "shop"]


def test_a_circle_of_dependencies_ends():
    book = {"a": profile(depends_on=["b"]), "b": profile(depends_on=["a"])}
    assert stopped_by(book) == {"a": ["b"], "b": ["a"]}


# ---- the demo company ------------------------------------------------------------------------


@pytest.fixture
def register(register_asset):
    def empty():
        with get_engine().begin() as connection:
            connection.execute(text("TRUNCATE company"))
            connection.execute(text("TRUNCATE audit_records CASCADE"))

    empty()

    def load(content=COMPANY):
        return import_csv(get_engine(), content, T, "ann", UserRole.RISK_OWNER)

    yield load
    empty()


@pytest.fixture
def client(register, monkeypatch):
    monkeypatch.setenv("ICD_DEV_ROLE", "risk_owner")
    return TestClient(app)


def test_the_demo_company_has_five_services_and_twelve_assets(register, client):
    assert (register().created, register().unchanged) == (12, 12)
    found = client.get("/business-profile").json()
    assert {s["service"]: len(s["assets"]) for s in found["services"]} == {
        "Payments": 3,
        "Store and orders": 3,
        "Shipping": 2,
        "Staff and administration": 2,
        "Operations and support": 2,
    }
    tiers = {a["asset_id"]: a["criticality_tier"] for s in found["services"] for a in s["assets"]}
    assert sorted(tiers.values()) == [1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 4]
    assert found["single_points_of_failure"] == ["pay-db-01", "pay-proc-01", "shop-db-01"]
    assert len(found["waiting_for_confirmation"]) == 12
    assert (found["company"], found["without_profile"]) == (None, [])


@pytest.mark.parametrize(
    ("changes", "line", "message"),
    [
        ({"web_01": {"catch_up_minutes": "61"}}, 5, "above the maximum downtime"),
        ({"web_01": {"copy_interval_minutes": "61"}}, 5, "recovery point"),
        ({"web_01": {"criticality_tier": "4"}}, 5, "tier 2, not tier 4"),
        ({"web_01": {"service": ""}}, 5, "not complete: service"),
        ({"web_01": {"data_class": "secret"}}, 5, "data_class"),
        ({"web_01": {"depends_on": "nowhere"}}, 5, "not in the asset register"),
        ({"login_01": {"max_downtime_minutes": "240"}}, 5, "login-01, which may be down for 240"),
        ({"web_01": {"asset_id": "profile"}}, 5, "reserved"),
    ],
    ids=["RTO+WRT", "RPO", "tier", "incomplete", "data class", "missing", "slower", "reserved"],
)
def test_a_wrong_profile_stops_the_whole_import(register, client, changes, line, message):
    result = register(company_csv(**changes))
    assert not result.applied
    assert [(p.line, message in p.message) for p in result.problems] == [(line, True)]
    assert client.get("/assets").json()["total"] == 0


def test_a_file_without_a_profile_keeps_the_stored_one(register):
    register()
    head = "asset_id,owner,business_function,criticality_tier,environment,hostnames,fixed_ips\n"
    row = "hr-01,New owner,Human resources system,{},production,hr-01,10.20.40.41\n"
    assert register((head + row.format(2)).encode()).updated == 1
    asset = get_asset(get_engine(), "hr-01")
    assert (asset.owner, asset.profile.service) == ("New owner", "Staff and administration")
    assert asset.recovery_time_minutes == 1440
    refused = register((head + row.format(4)).encode())
    assert "tier 2, not tier 4" in refused.problems[0].message


def test_the_old_columns_still_import():
    old = b"asset_id,owner,business_function,criticality_tier,environment\n"
    assert parse_csv(old + b"a,o,f,1,test\n")[1]  # still needs a name, as before
    good, wrong = parse_csv(old[:-1] + b",hostnames\na,o,f,1,test,a\n")
    assert (good[0][1].profile, wrong) == (None, [])


# ---- confirmation and changes ----------------------------------------------------------------


def body_of(asset, **changes):
    keep = ("owner", "business_function", "criticality_tier", "environment", "protected",
            "recovery_time_minutes", "recovery_point_minutes", "identifiers", "version",
            "profile")  # fmt: skip
    return {name: asset[name] for name in keep} | changes


def test_only_the_risk_owner_confirms_and_a_new_rating_needs_it_again(
    register, client, monkeypatch
):
    register()
    url = "/assets/hr-01/confirmation"
    asset = client.get("/assets/hr-01").json()
    assert (asset["rating_status"], asset["rating"]["impact"]) == ("unconfirmed", "high")
    monkeypatch.setenv("ICD_DEV_ROLE", "system_administrator")
    assert client.post(url, json={"version": 1, "note": "I agree"}).status_code == 403
    monkeypatch.setenv("ICD_DEV_ROLE", "risk_owner")
    assert client.post(url, json={"version": 1, "note": " "}).status_code == 422
    assert client.post(url, json={"version": 9, "note": "I agree"}).status_code == 409
    done = client.post(url, json={"version": 1, "note": "Agreed with HR"}).json()
    assert (done["rating_status"], done["version"]) == ("confirmed", 2)
    assert done["confirmation"]["confirmed_by"] == "analyst-dev"
    assert client.post(url, json={"version": 2, "note": "Again"}).status_code == 409

    # A new owner does not change the rating; stronger data does.
    done = client.put("/assets/hr-01", json=body_of(done, owner="Bob")).json()
    assert done["rating_status"] == "confirmed"
    data = done["profile"] | {"data_class": "customer_personal"}
    done = client.put("/assets/hr-01", json=body_of(done, profile=data, criticality_tier=1)).json()
    assert (done["rating_status"], done["rating"]["tier"]) == ("changed", 1)
    assert done["confirmation"]["rating"]["tier"] == 2  # the last confirmed one is not lost
    sources = [r["source"] for r in client.get("/assets/hr-01/history").json()["items"]]
    assert sources == ["csv", "confirmation", "manual", "manual"]
    with get_engine().connect() as connection:
        details = connection.scalar(
            text("SELECT details FROM audit_records WHERE event_type = 'asset.rating_confirmed'")
        )
    assert (details["impact"], details["note"]) == ("high", "Agreed with HR")


def test_a_change_of_one_asset_is_checked_against_the_others(register, client):
    register()
    login = client.get("/assets/login-01").json()
    slower = login["profile"] | {"max_downtime_minutes": 240}
    refused = client.put("/assets/login-01", json=body_of(login, profile=slower))
    assert refused.status_code == 409
    assert "web-01 may be down for 120 minutes" in refused.json()["error"]["message"].lower()
    # Taking the profile away would hide the limit, so it is refused as well.
    assert client.put("/assets/login-01", json=body_of(login, profile=None)).status_code == 409
    # Not speaking of the profile keeps it, and it must still fit.
    silent = body_of(login)
    del silent["profile"]
    assert client.put("/assets/login-01", json=silent).json()["profile"] == login["profile"]
    wrong = silent | {"version": 2, "criticality_tier": 4}
    answer = client.put("/assets/login-01", json=wrong)
    assert answer.status_code == 422
    assert "Value error" not in answer.json()["error"]["message"]
    assert client.get("/assets/login-01").json()["version"] == 2


def test_the_company_and_the_profile_for_other_tools(register, client):
    register()
    company = {"name": "Demo Shop", "sector": "E-commerce", "size": "medium"}
    assert client.put("/business-profile/company", json=company).json()["updated_by"]
    assert client.put("/business-profile/company", json=company | {"name": "Shop"}).is_success
    assert client.get("/business-profile").json()["company"]["name"] == "Shop"
    entry = next(
        i for i in client.get("/assets/profile").json()["items"] if i["asset_id"] == "pay-gw-01"
    )
    assert entry == {
        "asset_id": "pay-gw-01", "hostname": "pay-gw-01", "ip_or_url": "10.20.10.11",
        "service": "Payments", "criticality_tier": 1, "impact": "very_high",
        "rating_status": "unconfirmed", "mtd_minutes": 60, "rpo_minutes": 5,
        "applicable_standards": ["ISO 27001", "PCI DSS"],
    }  # fmt: skip
