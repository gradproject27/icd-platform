"""The response center: every simulated action, and a dry run of what an action would do."""

from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.incidents import EngineDep, _incident_row
from app.api.schemas import ContainmentList, SimulatedContainment
from app.assets.schemas import AssetMatch
from app.contracts import ActionState, ActionTarget, Incident, Level, ResponseAction, ScenarioId
from app.contracts.common import Id, JsonScalar, NonEmptyStr, _Contract
from app.db import get_engine
from app.incidents.models import IncidentRow
from app.incidents.projection import (
    ProjectedRisk,
    RiskAfterResponse,
    project,
    risk_after_response,
    target_asset_id,
)
from app.response.config import Rule
from app.response.freeze import check_freeze, rated_target, report_valid
from app.response.models import IncidentLifecycleRow, ResponseActionRow, SimulatedContainmentRow
from app.response.safety import SafetyReason, assess
from app.response.scenario_meta import load_scenario_meta
from app.response.targets import Targets

router = APIRouter()

Count = Annotated[int, Field(ge=0)]


class ResponseActionList(_Contract):
    items: list[ResponseAction] = Field(description="Newest first. Every action is simulated.")
    total: Count
    limit: Count
    offset: Count


class ScenarioPreview(_Contract):
    """A dry run. Nothing was recorded and nothing was done."""

    scenario_id: ScenarioId
    title: NonEmptyStr
    recommended: bool
    possible: bool
    missing: str | None = Field(description="Why the scenario cannot run on this incident.")
    target: ActionTarget | None
    parameters: dict[str, JsonScalar]
    impact: NonEmptyStr
    revert: NonEmptyStr
    comment_required: bool = Field(description="The approval must say why.")
    risk_after: ProjectedRisk | None = Field(
        description="Projected, never achieved: null for a scenario that does not isolate, that "
        "is not possible, or for a score without NIST SP 800-30."
    )


class ResponsePreview(_Contract):
    incident_id: Id
    policy_version: NonEmptyStr
    automatic_allowed: bool = Field(description="Whether the system may act without a person.")
    safety_reasons: list[SafetyReason]
    asset_explanation: NonEmptyStr
    scenarios: list[ScenarioPreview] = Field(
        description="Empty until the analysis has ended and the targets are known."
    )


class RuleDifference(_Contract):
    incident_id: Id
    incident_type: str | None
    host: NonEmptyStr
    asset_id: str | None
    tier: int | None
    certainty: Level
    harm: Level
    risk: Level
    automatic_allowed: bool = Field(description="false: the window opens and waits for a person.")
    safety_reasons: list[SafetyReason]


class ResponseRules(_Contract):
    """What opens a window now, and what the other rule would have opened. Nothing is done."""

    active: Rule
    policy_version: NonEmptyStr
    confidence_threshold: float
    analysed: Count = Field(description="Incidents with a valid analysis and a known target.")
    opened_by_risk: Count
    opened_by_attack: Count
    only_by_attack: list[RuleDifference] = Field(
        max_length=200, description="Incidents where the two rules differ, newest first."
    )


@router.get("/response-rules", response_model=ResponseRules)
def response_rules(response: EngineDep) -> ResponseRules:
    """Both rules on the stored incidents, for the person who decides which one to use."""
    config = response.config
    counts, only = {rule: 0 for rule in Rule}, []
    analysed = 0
    with Session(get_engine()) as session:
        rows = session.execute(
            select(IncidentRow, IncidentLifecycleRow)
            .join(IncidentLifecycleRow, IncidentLifecycleRow.incident_id == IncidentRow.incident_id)
            .where(IncidentLifecycleRow.target_host.is_not(None))
            .order_by(IncidentRow.created_at.desc(), IncidentRow.incident_id)
        ).all()
    for row, lifecycle in rows:
        incident = Incident.model_validate(row.data)
        if not report_valid(incident):
            continue
        analysed += 1
        targets = Targets(
            host=lifecycle.target_host,
            source_ip=lifecycle.target_source_ip,
            account=lifecycle.target_account,
        )
        asset_id = target_asset_id(lifecycle)
        opens = {
            rule: check_freeze(
                incident, targets, window_open=False, config=config.with_rule(rule),
                asset_id=asset_id,
            ).freeze
            for rule in Rule
        }  # fmt: skip
        for rule in Rule:
            counts[rule] += opens[rule]
        if opens[Rule.ATTACK] == opens[Rule.RISK_HIGH]:
            continue
        rated = rated_target(incident, targets.host, asset_id)
        match = {k: v for k, v in (lifecycle.target_asset or {}).items() if k != "seen_at"}
        safety = assess(targets, AssetMatch.model_validate(match), config)
        only.append(
            RuleDifference(
                incident_id=row.incident_id,
                incident_type=row.incident_type,
                host=targets.host,
                asset_id=asset_id,
                tier=safety.asset.criticality_tier,
                certainty=rated.certainty,
                harm=rated.harm,
                risk=rated.risk,
                automatic_allowed=safety.automatic_allowed,
                safety_reasons=list(safety.reasons),
            )
        )
    return ResponseRules(
        active=config.rule,
        policy_version=config.config_version,
        confidence_threshold=config.confidence_threshold,
        analysed=analysed,
        opened_by_risk=counts[Rule.RISK_HIGH],
        opened_by_attack=counts[Rule.ATTACK],
        only_by_attack=only[:200],
    )


@router.get("/response-actions", response_model=ResponseActionList)
def response_actions(
    state: ActionState | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ResponseActionList:
    query = select(ResponseActionRow)
    if state is not None:
        query = query.where(ResponseActionRow.state == state.value)
    with Session(get_engine()) as session:
        total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
        rows = session.scalars(
            query.order_by(ResponseActionRow.updated_at.desc(), ResponseActionRow.action_id)
            .limit(limit)
            .offset(offset)
        ).all()
    return ResponseActionList(
        items=[ResponseAction.model_validate(row.data) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/containments", response_model=ContainmentList)
def containments(
    status: Literal["active", "reverted"] | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> ContainmentList:
    """Simulated IP blocks of every incident, newest first."""
    query = select(SimulatedContainmentRow)
    if status is not None:
        query = query.where(SimulatedContainmentRow.status == status)
    order = (SimulatedContainmentRow.started_at.desc(), SimulatedContainmentRow.containment_id)
    with Session(get_engine()) as session:
        rows = session.scalars(query.order_by(*order).limit(limit)).all()
    names = SimulatedContainment.model_fields
    return ContainmentList(
        items=[SimulatedContainment(**{n: getattr(row, n) for n in names}) for row in rows]
    )


@router.get("/incidents/{incident_id}/response-preview", response_model=ResponsePreview)
def response_preview(incident_id: str, response: EngineDep) -> ResponsePreview:
    with Session(get_engine()) as session:
        risk = Incident.model_validate(_incident_row(session, incident_id).data).risk
        lifecycle = session.get(IncidentLifecycleRow, incident_id)
        asset_id = target_asset_id(lifecycle)
    if response.status_of(incident_id) is None:
        return ResponsePreview(
            incident_id=incident_id,
            policy_version=response.config.config_version,
            automatic_allowed=False,
            safety_reasons=[SafetyReason.NO_TARGET],
            asset_explanation="The analysis has not started, so no target is known yet.",
            scenarios=[],
        )
    meta = load_scenario_meta().scenarios
    previews = [response.preview(incident_id, scenario_id) for scenario_id in ScenarioId]
    safety = previews[0].safety
    known = any(p.target for p in previews)
    return ResponsePreview(
        incident_id=incident_id,
        policy_version=safety.config_version,
        automatic_allowed=safety.automatic_allowed,
        safety_reasons=list(safety.reasons),
        asset_explanation=safety.asset.explanation,
        scenarios=[
            ScenarioPreview(
                scenario_id=p.scenario_id,
                title=response.config.scenarios[p.scenario_id].title,
                recommended=p.recommended,
                possible=p.missing is None,
                missing=p.missing,
                target=p.target,
                parameters=p.parameters,
                impact=meta[p.scenario_id].impact,
                revert=meta[p.scenario_id].revert,
                comment_required=p.comment_required,
                risk_after=project(risk, p.target.host, asset_id)
                if p.target and p.scenario_id != ScenarioId.S4
                else None,
            )
            for p in previews
        ]
        if known
        else [],
    )


@router.get("/incidents/{incident_id}/risk-after-response", response_model=RiskAfterResponse)
def get_risk_after_response(incident_id: str) -> RiskAfterResponse:
    with Session(get_engine()) as session:
        incident = Incident.model_validate(_incident_row(session, incident_id).data)
        return risk_after_response(session, [incident])[incident_id]
