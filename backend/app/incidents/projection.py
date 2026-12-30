"""The risk of an incident once a response has isolated its target (M10-04, NR-13).

Worked out at every read from two stored things: the rating of the incident and whether the target
is isolated. Nothing is stored twice, so it can never be out of date. ICD's actions are simulated:
the result is what the action would achieve, always called projected, and the risk of the incident
itself never changes by it.
"""

from collections.abc import Sequence

from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.assets.schemas import normalize_hostname
from app.contracts import ActionState, Incident, Level, RiskAssessment, RiskLevel, ScenarioId
from app.contracts.common import Id, NonEmptyStr, _Contract
from app.correlation.nist import NistConfig, Rated, rank, text_of
from app.correlation.risk import RiskConfig, load_risk_config
from app.response.models import IncidentLifecycleRow, ResponseActionRow

_ISOLATING = (ScenarioId.S1.value, ScenarioId.S2.value, ScenarioId.S3.value)


class ProjectedRisk(_Contract):
    """What isolating one host would do to the risk. A projection: no real system is touched."""

    host: NonEmptyStr = Field(description="The host that is isolated.")
    before: Level
    before_score: int = Field(ge=0, le=100)
    after: Level
    after_score: int = Field(ge=0, le=100)
    after_level: RiskLevel
    reason: NonEmptyStr


class RiskAfterResponse(_Contract):
    incident_id: Id
    projected: ProjectedRisk | None = Field(description="null while nothing is isolated.")
    scenario_id: ScenarioId | None = Field(
        description="The simulated action behind it; null while a response window holds the host."
    )
    explanation: NonEmptyStr


def target_asset_id(row: IncidentLifecycleRow | None) -> str | None:
    match = (row.target_asset if row else None) or {}
    return match.get("asset_id") if match.get("status") == "matched" else None


def project(
    risk: RiskAssessment,
    host: str | None,
    asset_id: str | None = None,
    config: RiskConfig | NistConfig | None = None,
) -> ProjectedRisk | None:
    """Only the isolated host is safer: another attacked asset keeps its risk, and the highest
    one decides, as in the rating itself."""
    config = config or load_risk_config()
    if risk.nist is None or host is None or not isinstance(config, NistConfig):
        return None
    name = normalize_hostname(host)
    now = risk.nist.assets[0]
    held, others = None, []
    for asset in risk.nist.assets:
        same = normalize_hostname(asset.asset or "") == name
        if held is None and (same or (asset_id is not None and asset.asset_id == asset_id)):
            held = asset
        else:
            others.append(asset)
    after, reason = now.risk, f"{host} is not one of the assets that were rated."
    if held is not None:
        success = held.success_seen or held.outcome == "confirmed"
        rated = Rated(held.certainty, held.harm, held.likelihood, held.impact, held.risk)
        after = config.contained(rated, success_seen=success).risk
        reason = f"Isolating {host} would stop further harm there."
        if success:
            reason += " The attack had already worked, and that harm stays: one level less at most."
        elif after == held.risk:
            reason += " The risk there does not get lower by it."
        if others and rank(others[0].risk) > rank(after):
            after = others[0].risk
            reason += (
                f" {others[0].asset_id or others[0].asset or 'Another asset'} was attacked too and "
                f"is not isolated, so the risk stays {text_of(after)}."
            )
    score = config.scores[after]
    return ProjectedRisk(
        host=host,
        before=now.risk,
        before_score=risk.score,
        after=after,
        after_score=score,
        after_level=config.thresholds.level_for(score),
        reason=reason,
    )


def risk_after_response(
    session: Session, incidents: Sequence[Incident]
) -> dict[str, RiskAfterResponse]:
    ids = [i.incident_id for i in incidents]
    rows = {
        r.incident_id: r
        for r in session.scalars(
            select(IncidentLifecycleRow).where(IncidentLifecycleRow.incident_id.in_(ids))
        )
    }
    config = load_risk_config()
    ran = (ActionState.SIMULATED_SUCCEEDED.value, ActionState.SIMULATED_FAILED.value)
    last: dict[str, ResponseActionRow] = {}  # the newest action of each incident that has run
    holds: dict[str, ScenarioId] = {}  # the newest one that isolated
    for action in session.scalars(
        select(ResponseActionRow)
        .where(ResponseActionRow.incident_id.in_(ids), ResponseActionRow.state.in_(ran))
        .order_by(ResponseActionRow.updated_at, ResponseActionRow.action_id)
    ):
        last[action.incident_id] = action
        if action.state == ran[0] and action.scenario_id in _ISOLATING:
            holds[action.incident_id] = ScenarioId(action.scenario_id)

    found = {}
    for incident in incidents:
        row, action = rows.get(incident.incident_id), last.get(incident.incident_id)
        projected, scenario = None, None
        if row is not None and row.isolated:
            projected = project(incident.risk, row.target_host, target_asset_id(row), config)
            scenario = holds.get(incident.incident_id)
            if projected is None:
                text = "This score was not made with NIST SP 800-30, so nothing can be projected."
            elif scenario is None:
                text = "The host is isolated while the decision waits. The isolation is simulated."
            else:
                text = f"After the simulated action {scenario.value}. No real system was changed."
        elif action is None:
            text = "No response was carried out, so the risk is as it was rated."
        elif action.state == ran[1]:
            text = "The simulated action failed, so the risk is as it was rated."
        else:
            text = "The host is not isolated, so the risk is as it was rated."
        found[incident.incident_id] = RiskAfterResponse(
            incident_id=incident.incident_id,
            projected=projected,
            scenario_id=scenario,
            explanation=text,
        )
    return found
