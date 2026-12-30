"""Incident risk by NIST SP 800-30 (risk update, step 3): the tables, the worked incidents of the
design, the rules that must hold for every input, and what happens when something is not known."""

import itertools
import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.assets.matching import AssetIndex
from app.assets.schemas import Asset, Confirmation
from app.assets.store import parse_csv
from app.assets.weakness import Weakness
from app.contracts import Detection, Event, Level, RiskFlag
from app.correlation import check_level, correlate, load_config, load_risk_config, score_incidents
from app.correlation.nist import LEVELS, OUTCOMES, Impact, Rated, rank
from app.correlation.risk import score_incident
from app.detection.rules import active_rules
from app.incidents.projection import project
from app.soc.weaknesses import attack_options
from tests.correlation.test_risk_score import EVENTS, FIXTURES, NOW, T0, ev, incident_of

ROOT = Path(__file__).resolve().parents[3]
CORRELATION = load_config()
CONFIG = load_risk_config()
VL, L, M, H, VH = LEVELS
F = RiskFlag


def company(confirmed=True):
    """The 12 assets of the demo company, as the register holds them."""
    good, problems = parse_csv((ROOT / "fixtures/company/assets.csv").read_bytes())
    assert (len(good), problems) == (12, [])
    from app.assets.profile import rate

    found = {}
    for _line, a in good:
        rating = rate(a.profile)
        note = Confirmation(confirmed_by="o", confirmed_at=NOW, note="ok", rating=rating)
        found[a.asset_id] = Asset(
            **a.model_dump(),
            rating=rating,
            rating_status="confirmed" if confirmed else "unconfirmed",
            confirmation=note if confirmed else None,
            version=1,
            created_at=NOW,
            updated_at=NOW,
            updated_by="o",
        )
    return found


COMPANY = company()
REGISTER = AssetIndex.build(COMPANY.values())


def hit(n, rule_id, host=None, *, minutes=0, **fields):
    """An event that one of ICD's own rules found, with the rule's confidence and technique."""
    rule = next(r for r in active_rules().rules if r.id == rule_id)
    event = ev(n, minutes, status="unlabelled", host=host, **fields)
    detection = Detection(
        rule_id=rule.id, rule_version=str(rule.version), source="icd_rule", title=rule.title,
        severity=rule.severity, confidence=rule.confidence, technique_id=rule.technique,
        attack_type=active_rules().techniques[rule.technique],
    )  # fmt: skip
    return event.model_copy(update={"detections": [detection]})


def risk_of(events, register=REGISTER, config=CONFIG):
    flagged = [e.model_copy(update={"label": e.label.model_copy(update={"status": "flagged"})})
               for e in events]  # fmt: skip
    incident = incident_of(flagged)
    by_id = {e.event_id: e for e in events}
    risk = score_incident(incident, by_id, T0, NOW, config, CORRELATION, None, register)
    check_level(risk)
    return risk


# ---- the risk after the response (step 5) --------------------------------------------------------


@pytest.mark.parametrize(
    ("events", "before", "after"),
    [
        ([hit(1, "windows-lsass-dump", "pay-proc-01")], 100, 80),
        (
            [hit(1, "auth-brute-force", "login-01", extra={"action": "failed"}),
             hit(2, "auth-success-after-failures", "login-01", extra={"action": "success"})],
            100, 80,
        ),
        ([hit(1, "web-secret-file-read", "hr-01")], 80, 50),
        ([hit(1, "windows-log-cleared", "bkp-01")], 80, 50),
        ([hit(1, "web-sql-injection", "web-01")], 50, 50),
        ([hit(1, "web-sql-injection", "nobody-knows")], 50, 50),
        ([ev(1, attack="DoS", host="ship-01")], 50, 50),
        ([ev(1, attack="DoS", host="hr-01")], 20, 20),
        ([hit(1, "windows-suspicious-service", "dev-01")], 20, 20),
        ([hit(1, "web-scan", "web-01", extra={"action": "blocked"})], 20, 20),
    ],
)  # fmt: skip
def test_the_projected_risk_of_the_worked_incidents(events, before, after):
    risk = risk_of(events)
    found = project(risk, events[0].host)
    assert (found.before_score, found.after_score) == (before, after), found.reason
    assert project(risk, "somewhere-else").after_score == before


def test_only_the_isolated_asset_is_safer():
    events = [hit(1, "windows-lsass-dump", "pay-proc-01"), hit(2, "windows-log-cleared", "bkp-01")]
    risk = risk_of(events)
    assert risk.score == 100
    found = project(risk, "pay-proc-01")
    assert found.after_score == 80
    found = project(risk, "bkp-01")
    assert found.after_score == 100 and "pay-proc-01 was attacked too" in found.reason


def test_a_success_counts_also_when_another_event_decides():
    """The harm that was done stays, whichever event has the highest risk."""
    events = [hit(1, "web-secret-file-read", "web-01"), hit(2, "web-sql-injection", "web-01")]
    [asset] = risk_of(events).nist.assets
    assert asset.success_seen
    [asset] = risk_of([hit(1, "web-sql-injection", "web-01")]).nist.assets
    assert not asset.success_seen


def test_isolation_never_raises_a_risk_and_never_hides_a_success():
    for c, h, i in itertools.product(LEVELS, repeat=3):
        likelihood = CONFIG.likelihood[c][rank(h)]
        now = Rated(c, h, likelihood, i, CONFIG.risk[likelihood][rank(i)])
        free = CONFIG.contained(now, success_seen=False)
        done = CONFIG.contained(now, success_seen=True)
        assert rank(free.risk) <= rank(done.risk) <= rank(now.risk) <= rank(done.risk) + 1
        assert rank(free.harm) <= rank(L)


def test_the_old_formula_projects_nothing(monkeypatch):
    risk = risk_of([hit(1, "web-sql-injection", "web-01")])
    monkeypatch.setenv("ICD_RISK_CONFIG", "risk-v0.3.toml")
    assert project(risk, "web-01") is None


# ---- the worked incidents of the design --------------------------------------------------------


@pytest.mark.parametrize(
    ("events", "rated", "score", "missing"),
    [
        # Passwords stolen from memory on the payment processing server.
        ([hit(1, "windows-lsass-dump", "pay-proc-01")], (VH, VH, VH, VH, VH), 100, []),
        # Failed sign-ins, then one that worked, on the login service.
        (
            [hit(1, "auth-brute-force", "login-01", extra={"action": "failed"}),
             hit(2, "auth-success-after-failures", "login-01", extra={"action": "success"})],
            (H, VH, VH, VH, VH), 100, [],
        ),
        ([hit(1, "web-secret-file-read", "hr-01")], (H, VH, VH, H, H), 80, []),
        ([hit(1, "windows-log-cleared", "bkp-01")], (VH, VH, VH, H, H), 80, []),
        # SQL injection: the log does not show whether it worked.
        ([hit(1, "web-sql-injection", "web-01")], (H, M, M, H, M), 50, [F.OUTCOME_UNKNOWN]),
        (
            [hit(1, "web-sql-injection", "nobody-knows")], (H, M, M, H, M), 50,
            [F.ASSET_UNKNOWN, F.OUTCOME_UNKNOWN],
        ),
        # Denial of service uses the availability rating only: the HR system may be down 3 days.
        ([ev(1, attack="DoS", host="ship-01")], (VH, H, VH, M, M), 50, [F.OUTCOME_UNKNOWN]),
        ([ev(1, attack="DoS", host="hr-01")], (VH, H, VH, L, L), 20, [F.OUTCOME_UNKNOWN]),
        ([hit(1, "windows-suspicious-service", "dev-01")], (H, VH, VH, L, L), 20, []),
        # A blocked scan of the website.
        (
            [hit(1, "web-scan", "web-01", extra={"action": "blocked"})], (H, VL, L, H, L), 20, [],
        ),
    ],
)  # fmt: skip
def test_worked_incidents(events, rated, score, missing):
    risk = risk_of(events)
    top = risk.nist.assets[0]
    assert (top.certainty, top.harm, top.likelihood, top.impact, top.risk) == rated
    assert (risk.score, risk.flags) == (score, missing)
    assert top.missing == missing


# ---- rules that hold for every input -----------------------------------------------------------


def rate(confidence, stage, outcome, impact, corroborated=False):
    certainty = CONFIG.certainty_of(confidence, corroborated=corroborated)
    return CONFIG.rate(certainty, stage, outcome, impact)


def test_more_certainty_harm_or_impact_never_lowers_the_risk():
    confidences = (0.0, 0.29, 0.3, 0.5, 0.69, 0.7, 0.9, 1.0)
    count = 0
    for c, stage, o, i, more in itertools.product(
        range(len(confidences)), CONFIG.harm, range(3), range(5), (False, True)
    ):
        now = rank(rate(confidences[c], stage, OUTCOMES[o], LEVELS[i], more).risk)
        count += 1
        if c:
            assert rank(rate(confidences[c - 1], stage, OUTCOMES[o], LEVELS[i], more).risk) <= now
        if o:
            assert rank(rate(confidences[c], stage, OUTCOMES[o - 1], LEVELS[i], more).risk) <= now
        if i:
            assert rank(rate(confidences[c], stage, OUTCOMES[o], LEVELS[i - 1], more).risk) <= now
        if more:
            assert rank(rate(confidences[c], stage, OUTCOMES[o], LEVELS[i]).risk) <= now
    assert count == 8 * 6 * 3 * 5 * 2


def test_adding_evidence_never_lowers_and_repeating_it_changes_nothing():
    one = [hit(1, "web-sql-injection", "web-01")]
    alone = risk_of(one)
    for rule_id in {r.id for r in active_rules().rules}:
        for host in ("web-01", "pay-gw-01", "dev-01"):
            assert risk_of([*one, hit(2, rule_id, host)]).score >= alone.score
    many = [hit(n, "web-sql-injection", "web-01", minutes=n) for n in range(1, 300)]
    assert (risk_of(many).score, risk_of(many).nist) == (alone.score, alone.nist)


def test_two_stages_raise_the_certainty_one_level():
    scan, inject = hit(1, "web-scan", "web-01"), hit(2, "web-sql-injection", "web-01")
    assert risk_of([inject]).nist.assets[0].certainty == H
    both = risk_of([scan, inject])
    assert both.nist.assets[0].certainty == VH and both.score == 80
    assert "one level more because 2 attack stages were seen" in both.nist.assets[0].reasons[0]
    # An attack of unknown type is not a stage.
    nameless = ev(3, attack=None, host="web-01")
    assert risk_of([inject, nameless]).nist.assets[0].certainty in (H, VH)
    assert not any(
        "one level more" in r for r in risk_of([inject, nameless]).nist.assets[0].reasons
    )


def test_the_highest_asset_decides_and_every_asset_is_listed():
    risk = risk_of([hit(1, "windows-log-cleared", "dev-01"),
                    hit(2, "windows-log-cleared", "pay-db-01"),
                    hit(3, "windows-log-cleared", "ship-01")])  # fmt: skip
    assert [(a.asset_id, a.risk) for a in risk.nist.assets] == [
        ("pay-db-01", VH), ("ship-01", M), ("dev-01", L)]  # fmt: skip
    assert risk.nist.assets_rated == 3 and risk.score == 100
    # Two names of one asset are one asset.
    address = next(i.value for i in COMPANY["web-01"].identifiers if i.kind == "ip")
    same = risk_of([hit(1, "web-scan", "web-01"), hit(2, "web-scan", None, dst_ip=address)])
    assert same.nist.assets_rated == 1


def test_a_scan_of_many_hosts_lists_ten():
    risk = risk_of([hit(n, "web-scan", f"host-{n}") for n in range(1, 30)])
    assert (len(risk.nist.assets), risk.nist.assets_rated) == (10, 29)


# ---- proof, and what is not known --------------------------------------------------------------


def test_only_the_named_rules_prove_that_an_attack_worked():
    assert CONFIG.proof_rules <= {r.id for r in active_rules().rules}
    for rule in active_rules().rules:
        outcome = risk_of([hit(1, rule.id, "web-01")]).nist.assets[0].outcome
        assert outcome == ("confirmed" if rule.id in CONFIG.proof_rules else "unknown")
    allowed = hit(1, "web-sql-injection", "web-01", extra={"action": "allowed", "status": 200})
    assert risk_of([allowed]).nist.assets[0].outcome == "unknown"


@pytest.mark.parametrize(
    ("status", "outcome"), [(200, "unknown"), (403, "blocked"), (404, "blocked"), (500, "unknown")]
)
def test_a_server_error_does_not_mean_that_the_attack_was_stopped(status, outcome):
    extra = {"action": "success" if status < 400 else "failed", "status": status}
    event = hit(1, "web-sql-injection", "web-01", extra=extra)
    assert risk_of([event]).nist.assets[0].outcome == outcome


def test_text_of_the_uploaded_log_can_not_prove_or_raise():
    plain = risk_of([hit(1, "web-sql-injection", "web-01")])
    loud = risk_of([hit(1, "web-sql-injection", "web-01", extra={"severity": "critical"})])
    assert loud.nist == plain.nist


def test_an_unconfirmed_or_changed_rating():
    event = [hit(1, "windows-log-cleared", "dev-01")]
    assert risk_of(event).score == 20
    never = AssetIndex.build(company(confirmed=False).values())
    risk = risk_of(event, never)
    assert (risk.score, risk.flags) == (80, [F.IMPACT_UNCONFIRMED])
    assert risk.nist.assets[0].impact_basis == "assumed"
    assert "has not confirmed a rating of dev-01" in risk.nist.assets[0].reasons[3]
    # The last confirmed rating applies until the newer one is confirmed.
    changed = COMPANY["dev-01"].model_copy(update={"rating_status": "changed"})
    risk = risk_of(event, AssetIndex.build([changed]))
    assert (risk.score, risk.flags) == (20, [F.IMPACT_UNCONFIRMED])
    assert risk.nist.assets[0].impact_basis == "last_confirmed"
    # Without its profile, nothing says that the old rating is still about the same thing.
    bare = COMPANY["dev-01"].model_copy(update={"profile": None, "rating_status": "none"})
    assert risk_of(event, AssetIndex.build([bare])).score == 80


def test_an_address_that_may_change_hands_never_lowers_the_risk():
    loose = COMPANY["dev-01"].model_copy(
        update={"identifiers": [i.model_copy(update={"fixed": False})
                                for i in COMPANY["dev-01"].identifiers if i.kind == "ip"]}
    )  # fmt: skip
    address = loose.identifiers[0].value
    risk = risk_of([hit(1, "windows-log-cleared", None, dst_ip=address)], AssetIndex.build([loose]))
    assert (risk.score, risk.flags) == (80, [F.ASSET_UNKNOWN])


def test_a_confirmed_very_high_asset_ranks_above_an_unregistered_one():
    event = "windows-log-cleared"
    assert risk_of([hit(1, event, "pay-db-01")]).score > risk_of([hit(1, event, "what")]).score


def test_the_factors_add_up_and_explain():
    risk = risk_of([hit(1, "web-secret-file-read", "hr-01")])
    assert [f.name for f in risk.factors] == ["likelihood", "impact"]
    assert sum(f.contribution for f in risk.factors) == pytest.approx(risk.score)
    assert (risk.likelihood, risk.impact, risk.config_version) == (1.0, 0.8, "nist-v2")
    assert risk.nist.assets[0].reasons == [
        "Certainty high: detection confidence 0.80",
        "Harm very high: stage exploitation, success is confirmed by rule web-secret-file-read",
        "Likelihood very high: certainty and harm (NIST Table G-5)",
        "Impact high: confirmed by the Risk Owner",
        "Risk high: likelihood and impact (NIST Table I-2)",
    ]
    assert risk.nist.assets[0].stride == ["Tampering", "Elevation of privilege"]
    assert "rule web-secret-file-read" in risk.top_contributors[0].reason


def test_every_attack_type_of_the_correlation_has_a_stage_with_a_harm_row():
    for attack_type, stage in CORRELATION.attack_type_stages.items():
        assert CONFIG.stage_of(attack_type, CORRELATION.stage_names[stage]) != "unknown"
    assert set(CONFIG.stride) <= set(CORRELATION.attack_type_stages)


# ---- the shared fixture ------------------------------------------------------------------------


def test_fixture_matches_the_expected_file_in_any_order():
    config = load_risk_config(assets_path=FIXTURES / "assets.toml")
    expected = json.loads((FIXTURES / "expected-risk.json").read_text(encoding="utf-8"))
    for events in (EVENTS, EVENTS[::-1]):
        incidents = correlate(events, CORRELATION, NOW).incidents
        scored = score_incidents(incidents, events, NOW, config, CORRELATION)
        got = {next(k.event_id for k in i.events if not k.link_keys): i.risk for i in scored}
        for item in expected["incidents"]:
            risk = got[item["start_event_id"]]
            top = risk.nist.assets[0]
            assert item == {
                "label": item["label"],
                "start_event_id": item["start_event_id"],
                "score": risk.score,
                "level": risk.level,
                **{k: getattr(top, k) for k in
                   ("asset", "certainty", "harm", "likelihood", "impact", "risk")},
                "assets_rated": risk.nist.assets_rated,
                "flags": risk.flags,
            }, item["label"]  # fmt: skip


# ---- the configuration -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        ({"likelihood": {**CONFIG.likelihood, H: (VH, L, L, L, L)}}, "never fall"),
        ({"risk": {VH: CONFIG.risk[VH]}}, "five rows"),
        ({"harm": {**CONFIG.harm, "exploitation": (H, M, L)}}, "never fall"),
        ({"harm": {"exploitation": (L, M, H)}}, "unknown stage"),
        ({"stages": {"X": "nowhere"}}, "no harm row"),
        ({"scores": {**CONFIG.scores, VL: 30}}, "scores must rise"),
        ({"certainty": ((VH, 0.5), (H, 0.7), (M, 0.4), (L, 0.3))}, "must fall"),
        ({"corroboration_stages": 1}, "two stages"),
        ({"stride": {"DoS": ("Something",)}}, "STRIDE"),
    ],
)  # fmt: skip
def test_a_mistake_in_the_configuration_is_refused(change, problem):
    with pytest.raises(ValueError, match=problem):
        replace(CONFIG, **change)


def test_scores_agree_with_the_thresholds():
    levels = [CONFIG.thresholds.level_for(CONFIG.scores[lv]).value for lv in LEVELS]
    assert levels == ["low", "low", "medium", "high", "high"]
    assert Impact(Level.LOW, Level.HIGH, Level.VERY_LOW).highest == H


def test_the_archived_formula_can_still_be_chosen(monkeypatch):
    monkeypatch.setenv("ICD_RISK_CONFIG", "risk-v0.3.toml")
    old = load_risk_config()
    assert old.config_version == "risk-v0.3"
    risk = risk_of([ev(1, attack="Exploits", host="web-01")], None, old)
    assert risk.nist is None and risk.score == 60


def test_event_and_time_do_not_matter_beyond_the_evidence():
    event = hit(1, "web-sql-injection", "web-01")
    later = Event.model_validate(
        event.model_dump() | {"timestamp": datetime(2026, 3, 1, tzinfo=UTC)}
    )
    assert risk_of([event]).nist == risk_of([later]).nist


# ---- weaknesses (step 4) -----------------------------------------------------------------------


def weak(asset_id="web-01", name="CWE-89", attacks=("web-sql-injection",), fixed_on=None):
    known = {asset_id: [Weakness(name, frozenset(attacks), fixed_on)]}
    register = AssetIndex.build(COMPANY.values())
    register.weaknesses = known
    return register


def wazuh(title, groups="web, attack"):
    event = ev(1, 0, status="unlabelled", host="web-01", extra={"wazuh_groups": groups})
    found = Detection(rule_id="wazuh:31166", rule_version="source", source="source_tool",
                      title=title, severity="high", confidence=0.7)  # fmt: skip
    return event.model_copy(update={"detections": [found]})


def top_of(event, register):
    return risk_of([event], register).nist.assets[0]


def test_a_verified_weakness_that_the_attack_uses_adds_one_level_of_harm():
    injection = hit(1, "web-sql-injection", "web-01")
    before, after = risk_of([injection]), risk_of([injection], weak())
    top = after.nist.assets[0]
    assert (top.certainty, top.harm, top.likelihood, top.impact, top.risk) == (H, H, H, H, H)
    assert (before.score, after.score, top.weaknesses) == (50, 80, ["CWE-89"])
    assert top.reasons[1].endswith("one level more because the verified weakness CWE-89 was open")


@pytest.mark.parametrize(
    ("event", "register"),
    [
        (hit(1, "web-sql-injection", "web-01"), weak("hr-01")),  # of another asset
        (hit(1, "web-path-traversal", "web-01"), weak()),  # another attack
        (hit(1, "web-sql-injection", "web-01"), weak(fixed_on=T0.date() - timedelta(days=1))),
        (hit(1, "web-sql-injection", "nobody-knows"), weak("nobody-knows")),  # not registered
        (wazuh("Something else"), weak(name="CVE-2021-44228")),
        # Wazuh's scanner says that the weakness exists. Nobody used it.
        (
            wazuh("CVE-2021-44228 affects log4j", "vulnerability-detector"),
            weak(name="CVE-2021-44228"),
        ),
    ],
)
def test_a_weakness_that_this_attack_did_not_use_changes_nothing(event, register):
    assert top_of(event, register) == top_of(event, REGISTER)


def test_a_blocked_attempt_did_not_use_it():
    top = top_of(hit(1, "web-sql-injection", "web-01", extra={"action": "blocked"}), weak())
    assert (top.harm, top.weaknesses) == (L, ["CWE-89"])
    assert "one level more" not in top.reasons[1]


def test_a_repair_does_not_change_what_happened_before_it():
    attack = hit(1, "web-sql-injection", "web-01")
    assert top_of(attack, weak(fixed_on=T0.date())).harm == H


def test_it_is_found_by_technique_or_by_the_cve_that_a_tool_names():
    by_type = weak(attacks=["Exploit Public-Facing Application"])
    assert top_of(hit(1, "web-path-traversal", "web-01"), by_type).harm == H
    event = wazuh("Log4j RCE attempt (cve-2021-44228)")
    assert top_of(event, weak(name="CVE-2021-44228", attacks=[])).harm == H


def test_a_weakness_never_lowers_a_risk_and_never_passes_very_high():
    for stage, outcome in itertools.product(CONFIG.harm, OUTCOMES):
        without = CONFIG.harm_of(stage, outcome)
        added = rank(CONFIG.harm_of(stage, outcome, weakness=True)) - rank(without)
        assert added == (0 if outcome == "blocked" or without == VH else 1)


def test_every_attack_that_can_use_a_weakness_has_a_harm_row():
    options = attack_options()
    assert {"web-sql-injection", "Brute Force"} <= set(options) and "web-scan" not in options
