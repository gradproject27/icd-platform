"""The response center: every simulated action, and a dry run of what an action would do."""

from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.incidents import EngineDep, _incident_row
from app.api.schemas import ContainmentList, SimulatedContainment
from app.contracts import ActionState, ActionTarget, ResponseAction, ScenarioId
from app.contracts.common import Id, JsonScalar, NonEmptyStr, _Contract
from app.db import get_engine
from app.response.models import ResponseActionRow, SimulatedContainmentRow
from app.response.safety import SafetyReason
from app.response.scenario_meta import load_scenario_meta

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


class ResponsePreview(_Contract):
    incident_id: Id
    policy_version: NonEmptyStr
    automatic_allowed: bool = Field(description="Whether the system may act without a person.")
    safety_reasons: list[SafetyReason]
    asset_explanation: NonEmptyStr
    scenarios: list[ScenarioPreview] = Field(
        description="Empty until the analysis has ended and the targets are known."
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
        _incident_row(session, incident_id)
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
            )
            for p in previews
        ]
        if known
        else [],
    )
