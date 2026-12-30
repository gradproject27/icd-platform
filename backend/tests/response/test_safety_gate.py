"""P0-08: what the system may do without a person. Every case the policy names: tiers, protected
assets and networks, unknown and uncertain assets, expiry, a change while the window is open, and
a restart between the selection and the simulated action."""

import os
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from app.assets.schemas import AssetMatch
from app.assets.store import get_asset, update_asset
from app.contracts import ActionState, AuditEventType, IncidentStatus, UserRole
from app.db import get_engine
from app.response import Targets
from app.response.clock import FakeClock
from app.response.engine import (
    DecisionRefused,
    DecisionType,
    ExpiryResult,
    RefusalReason,
    ResponseEngine,
)
from app.response.safety import SafetyReason, assess
from tests.conftest import confirm, profile_of

E, S, R = AuditEventType, IncidentStatus, SafetyReason
T0 = datetime(2026, 11, 2, 9, 15, tzinfo=UTC)
ANALYST = dict(actor="usr-analyst-1", role=UserRole.SOC_ANALYST)
HOST = Targets("web-01", "203.0.113.9", None)


def match(status="matched", tier=3, protected=False, confirmed=None):
    return AssetMatch(status=status, explanation="x", asset_id="a", criticality_tier=tier,
                      protected=protected, impact_confirmed=confirmed)  # fmt: skip


@pytest.mark.parametrize(
    ("asset", "targets", "reasons"),
    [
        (match(tier=4), HOST, ()),
        (match(tier=3), HOST, ()),
        (match(tier=3, confirmed=True), HOST, ()),
        (match(tier=3, confirmed=False), HOST, (R.IMPACT_UNCONFIRMED,)),
        (match("uncertain", tier=4, confirmed=False), HOST, (R.ASSET_UNCERTAIN,)),
        (match(tier=2), HOST, (R.CRITICAL_ASSET,)),
        (match(tier=1), HOST, (R.CRITICAL_ASSET,)),
        (match(tier=4, protected=True), HOST, (R.PROTECTED_ASSET,)),
        (match("uncertain", tier=4), HOST, (R.ASSET_UNCERTAIN,)),
        (match("ambiguous", tier=None), HOST, (R.ASSET_UNCERTAIN,)),
        (match("unknown", tier=None), HOST, (R.ASSET_UNKNOWN,)),
        (match(tier=4), Targets("127.0.0.1", None, None), (R.PROTECTED_NETWORK,)),
        (match(tier=4), Targets("web-01", "169.254.1.1", None), (R.PROTECTED_NETWORK,)),
        (match(tier=4), Targets(None, None, None), (R.NO_TARGET,)),
    ],
)
def test_every_rule(config, asset, targets, reasons):
    verdict = assess(targets, asset, config)
    assert verdict.reasons == reasons
    assert verdict.automatic_allowed == (not reasons)


def test_the_policy_can_not_allow_tiers_1_and_2(config):
    from dataclasses import replace

    with pytest.raises(ValueError, match="need a person"):
        replace(config, automatic_tiers=frozenset({2, 3}))


# ---- through the engine ----------------------------------------------------------------------


@pytest.fixture
def clock():
    return FakeClock(T0)


@pytest.fixture
def response(clock, config):
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("DATABASE_URL is not set")
    with get_engine().begin() as connection:
        connection.execute(
            text(
                "TRUNCATE audit_records, response_actions, response_windows, "
                "incident_status_history, incident_lifecycle RESTART IDENTITY CASCADE"
            )
        )
    return ResponseEngine(get_engine(), clock, config)


@pytest.fixture
def freeze(response, incident_a, events, analysed):
    def run() -> str:
        response.register(incident_a)
        response.start_analysis(incident_a.incident_id)
        assert response.record_analysis(analysed(incident_a, 0.9), events).froze
        return incident_a.incident_id

    return run


def change(host="web-01", **values):
    """Change the target's register entry, as a person would."""
    current = get_asset(get_engine(), f"asset-{host}")
    data = current.model_dump(exclude={"asset_id", "version", "rating", "rating_status",
                                       "confirmation", "created_at", "updated_at",
                                       "updated_by"})  # fmt: skip
    if tier := values.get("criticality_tier"):
        values["profile"] = profile_of(tier)
    wanted = type(current).__mro__[1].model_validate(data | values)
    asset = update_asset(get_engine(), current.asset_id, wanted, current.version, T0, "usr-admin-1",
                         UserRole.SYSTEM_ADMINISTRATOR)  # fmt: skip
    return confirm(asset) if tier else asset


def target(response, incident_id):
    with get_engine().connect() as connection:
        return connection.scalar(
            text("SELECT target_host FROM incident_lifecycle WHERE incident_id = :i"),
            {"i": incident_id},
        )


def types(response, incident_id):
    return [r.event_type for r in response.audit_trail(incident_id)]


def test_a_tier_3_asset_is_isolated_and_the_expiry_acts(response, freeze, clock):
    incident_id = freeze()
    assert response.isolated(incident_id) is True
    clock.advance(60)
    [outcome] = response.expire_due()
    assert (outcome.result, outcome.status) == (ExpiryResult.SELECTED, S.RESOLVED)


UNSAFE = [
    ({"criticality_tier": 1}, "critical_asset"),
    ({"criticality_tier": 2}, "critical_asset"),
    ({"protected": True}, "protected_asset"),
]


@pytest.mark.parametrize(("values", "reason"), UNSAFE)
def test_a_critical_or_protected_asset_is_never_touched_by_the_system(
    response, freeze, clock, values, reason
):
    for host in ("web-01", "db-01", "file-01"):
        change(host, **values)
    incident_id = freeze()
    assert response.isolated(incident_id) is False
    assert E.ACTION_SIMULATED not in types(response, incident_id)
    clock.advance(60)
    [outcome] = response.expire_due()
    assert (outcome.result, outcome.status) == (ExpiryResult.ESCALATED, S.ESCALATED)
    assert response.actions_of(incident_id) == []
    assert E.ACTION_SIMULATED not in types(response, incident_id)
    escalated, notified = response.audit_trail(incident_id)[-2:]
    assert escalated.event_type == E.RESPONSE_SAFETY_ESCALATED
    assert escalated.details["safety_reasons"] == reason
    assert escalated.details["policy_version"] == "response-v2"
    assert escalated.details["asset_version"] == (4 if "criticality_tier" in values else 3)
    assert notified.details == {
        "recipients": "soc_analyst,soc_manager",
        "reason": "safety_escalated",
    }
    assert response.run_pending_actions() == []


def test_an_unregistered_target_escalates(response, freeze, clock):
    with get_engine().begin() as connection:
        connection.execute(
            text(
                "TRUNCATE risk_treatments, risks, vulnerabilities, "
                "asset_identifiers, asset_revisions, assets"
            )
        )
    incident_id = freeze()
    assert response.isolated(incident_id) is False
    clock.advance(60)
    [outcome] = response.expire_due()
    assert outcome.status == S.ESCALATED
    details = response.audit_trail(incident_id)[-2].details
    assert (details["asset_status"], details["safety_reasons"]) == ("unknown", "asset_unknown")


def test_an_asset_that_becomes_protected_during_the_window(response, freeze, clock):
    incident_id = freeze()
    assert response.isolated(incident_id) is True
    change(target(response, incident_id), protected=True)
    clock.advance(60)
    [outcome] = response.expire_due()
    assert outcome.result == ExpiryResult.ESCALATED
    assert response.isolated(incident_id) is False  # the simulated isolation is taken back
    assert E.ISOLATION_RELEASED in types(response, incident_id)


def test_a_name_that_moved_to_another_asset_is_not_acted_on(
    response, freeze, clock, register_asset
):
    incident_id = freeze()
    host = target(response, incident_id)
    moved = T0 - timedelta(days=1)  # after the attack in the fixture, before the window
    old = get_asset(get_engine(), f"asset-{host}").identifiers[0]
    change(host, identifiers=[old.model_copy(update={"valid_to": moved})])
    from app.assets.schemas import AssetCreate
    from app.assets.store import create_asset

    create_asset(
        get_engine(),
        AssetCreate(asset_id="new-owner", owner="o", business_function="f", criticality_tier=4,
                    environment="production", identifiers=[{"kind": "hostname", "value": host}]),
        T0, "usr-admin-1", UserRole.SYSTEM_ADMINISTRATOR,
    )  # fmt: skip
    clock.advance(60)
    [outcome] = response.expire_due()
    assert outcome.result == ExpiryResult.ESCALATED
    details = next(
        r.details
        for r in response.audit_trail(incident_id)
        if r.event_type == E.RESPONSE_SAFETY_ESCALATED
    )
    assert details["asset_status"] == "ambiguous"
    assert "at the time of the attack" in details["asset_explanation"]


def test_a_selected_action_is_judged_again_after_a_restart(response, freeze, clock, monkeypatch):
    """The process stops after the selection is stored; the asset is protected before it is back."""
    incident_id = freeze()
    clock.advance(60)
    monkeypatch.setattr(
        ResponseEngine, "_run_action", lambda self, action_id: (S.RESPONSE_IN_PROGRESS, None)
    )
    response.expire_due()
    monkeypatch.undo()
    change(target(response, incident_id), protected=True)
    [_] = response.run_pending_actions()
    [action] = response.actions_of(incident_id)
    assert action.state == ActionState.SIMULATED_FAILED
    assert action.failure_reason == "safety gate: protected_asset"
    assert response.status_of(incident_id) == S.ESCALATED


@pytest.mark.parametrize(("values", "reason"), UNSAFE)
def test_a_person_may_act_on_a_critical_asset_but_must_say_why(response, freeze, values, reason):
    for host in ("web-01", "db-01", "file-01"):
        change(host, **values)
    incident_id = freeze()
    with pytest.raises(DecisionRefused) as refused:
        response.decide(incident_id, DecisionType.APPROVE, **ANALYST)
    assert refused.value.reason == RefusalReason.COMMENT_REQUIRED
    assert response.window_of(incident_id).status == "open"
    done = response.decide(
        incident_id, DecisionType.APPROVE, comment="Owner agreed by phone", **ANALYST
    )
    assert done.status == S.RESOLVED


def test_a_person_can_decide_after_the_safety_escalation(response, freeze, clock):
    for host in ("web-01", "db-01", "file-01"):
        change(host, criticality_tier=1)
    incident_id = freeze()
    clock.advance(60)
    response.expire_due()
    done = response.decide(
        incident_id, DecisionType.NO_ACTION, comment="Known maintenance", **ANALYST
    )
    assert done.status == S.RESOLVED
