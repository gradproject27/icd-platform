"""Incident, response-window and decision endpoints for the dashboard (Step 8, W3-D9).

Thin wiring only: the incidents come from C1's store (migration 0005, C3's correlation and risk
as stored), the status, window, decisions and audit from C5's response engine. Nothing here
computes a risk score, picks a scenario or changes the engine's rules.

Who may call what is decided in front of every route (app/auth/access.py, P0-03). A decision is
recorded as the signed-in user; nothing in a request can name another one.
"""

import asyncio
import time
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Engine, func, or_, select
from sqlalchemy.orm import Session

from app.analysis.confidence import ConfidenceBasis
from app.analysis.grounding import MASKED_TOKEN
from app.analysis.store import latest_report, load_confidence_basis
from app.api.alerts import alert_counts_for_incident
from app.api.errors import ApiException
from app.api.schemas import (
    AuditTrail,
    ContainmentList,
    ContinuedIncident,
    DecisionRecord,
    DecisionRequest,
    EntityRiskIncident,
    EntityRiskItem,
    EntityRiskList,
    ErrorCode,
    HourCount,
    IncidentCounts,
    IncidentEntities,
    IncidentEventItem,
    IncidentEventList,
    IncidentKeyFacts,
    IncidentList,
    IncidentSummary,
    JobAccepted,
    NotificationList,
    OriginalRecord,
    RecentDecision,
    RecentDecisionList,
    ResponseWindow,
    RiskLevelFilter,
    ScenarioCatalogue,
    ScenarioItem,
    SimulatedContainment,
)
from app.assets.schemas import RatedAsset
from app.audit.log import append_audit
from app.auth.access import (
    POLICY_VIOLATION,
    CurrentIdentity,
    RawReader,
    audit_raw_view,
    still_allowed,
)
from app.auth.permissions import Permission
from app.cases.models import IncidentCaseRow
from app.cases.store import Verdict, write_verdict
from app.contracts import (
    AnalysisReport,
    AnalysisStatus,
    AuditEventType,
    AuditRecord,
    Event,
    Incident,
    IncidentStatus,
    LabelStatus,
    ScenarioId,
    Severity,
)
from app.correlation.entity_risk import (
    EntityRiskConfig,
    EntityRiskReport,
    entity_risk,
    load_entity_risk_config,
)
from app.db import get_engine
from app.detection.models import AlertEventRow, AlertRow
from app.evidence.store import load_masking_map, unmask_report
from app.incidents.key_facts import key_facts
from app.incidents.models import IncidentEventRow, IncidentRow
from app.incidents.store import RISK_ORDER, RISK_ORDER_REVERSED, load_assessments
from app.ingest.lines import read_original
from app.jobs.analysis import queue_analysis
from app.jobs.queue import utcnow
from app.models import EventRow
from app.response.clock import DatabaseClock
from app.response.engine import DecisionRefused, RefusalReason, ResponseEngine, WindowView
from app.response.engine import DecisionType as EngineDecision
from app.response.lifecycle import TransitionRefused
from app.response.models import AuditRow, IncidentLifecycleRow
from app.response.scenario_meta import load_scenario_meta
from app.settings import get_settings

router = APIRouter()

# Largest page of each list, and the default, so older callers still get what they got.
MAX_INCIDENTS = 1000
MAX_INCIDENT_EVENTS = 1000


def response_engine() -> ResponseEngine:
    """C5's engine on the database clock; tests override this with a FakeClock."""
    engine = get_engine()
    return ResponseEngine(engine, DatabaseClock(engine))


EngineDep = Annotated[ResponseEngine, Depends(response_engine)]


def _not_found(incident_id: str) -> ApiException:
    return ApiException(404, ErrorCode.NOT_FOUND, f"No incident with ID {incident_id} exists.")


def _entities(rows: Iterable[tuple[str | None, str | None, str | None, str | None]]):
    hosts, users, ips = set(), set(), set()
    for host, user, src_ip, dst_ip in rows:
        if host:
            hosts.add(host)
        if user:
            users.add(user)
        ips.update(ip for ip in (src_ip, dst_ip) if ip)
    return IncidentEntities(hosts=sorted(hosts), users=sorted(users), ips=sorted(ips))


def _summaries(engine: Engine, rows: list[IncidentRow]) -> list[IncidentSummary]:
    """Incident rows with their entities and the engine's status and recommendation."""
    ids = [row.incident_id for row in rows]
    if not ids:
        return []
    with Session(engine) as session:
        entity_rows = session.execute(
            select(
                IncidentEventRow.incident_id,
                EventRow.host,
                EventRow.user,
                EventRow.src_ip,
                EventRow.dst_ip,
            )
            .distinct()  # an incident has up to 500 events and few entities
            .join(
                EventRow,
                (EventRow.upload_id == IncidentEventRow.upload_id)
                & (EventRow.event_id == IncidentEventRow.event_id),
            )
            .where(IncidentEventRow.incident_id.in_(ids))
        ).all()
        lifecycle = {
            row.incident_id: row
            for row in session.scalars(
                select(IncidentLifecycleRow).where(IncidentLifecycleRow.incident_id.in_(ids))
            )
        }
        evidence = (
            select(
                IncidentEventRow.incident_id,
                func.bool_or(EventRow.label_status == LabelStatus.FLAGGED.value),
            )
            .join(
                EventRow,
                (EventRow.upload_id == IncidentEventRow.upload_id)
                & (EventRow.event_id == IncidentEventRow.event_id),
            )
            .where(IncidentEventRow.incident_id.in_(ids), IncidentEventRow.role == "flagged")
            .group_by(IncidentEventRow.incident_id)
        )
        labelled = dict(session.execute(evidence).all())
        raised: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
        for incident_id, source, alert_id in session.execute(
            select(IncidentEventRow.incident_id, AlertRow.source, AlertRow.alert_id)
            .join(
                AlertEventRow,
                (AlertEventRow.upload_id == IncidentEventRow.upload_id)
                & (AlertEventRow.event_id == IncidentEventRow.event_id),
            )
            .join(AlertRow, AlertRow.alert_id == AlertEventRow.alert_id)
            .where(
                IncidentEventRow.incident_id.in_(ids),
                alert_counts_for_incident(),
                AlertEventRow.role == "match",
            )
            .distinct()
        ):
            raised[incident_id][source].add(alert_id)
        uploads = dict(
            session.execute(
                select(
                    IncidentEventRow.incident_id,
                    func.count(IncidentEventRow.upload_id.distinct()),
                )
                .where(IncidentEventRow.incident_id.in_(ids))
                .group_by(IncidentEventRow.incident_id)
            ).all()
        )
        continued_by: dict[str, list[str]] = defaultdict(list)
        for later, before in session.execute(
            select(IncidentRow.incident_id, IncidentRow.continues_incident_id)
            .where(IncidentRow.continues_incident_id.in_(ids))
            .order_by(IncidentRow.first_event_at, IncidentRow.incident_id)
        ):
            continued_by[before].append(later)
        cases = {
            row.incident_id: row
            for row in session.scalars(
                select(IncidentCaseRow).where(IncidentCaseRow.incident_id.in_(ids))
            )
        }
    by_incident = defaultdict(list)
    for incident_id, *values in entity_rows:
        by_incident[incident_id].append(tuple(values))
    items = []
    for row in rows:
        incident = Incident.model_validate(row.data)
        tracked = lifecycle.get(row.incident_id)
        if tracked is not None:
            # C5's engine owns the status once it tracks the incident (response-engine.md 6).
            incident = incident.model_copy(update={"status": IncidentStatus(tracked.status)})
        alerts, case = raised[row.incident_id], cases.get(row.incident_id)
        items.append(
            IncidentSummary(
                detected_by=[
                    *sorted(alerts),
                    *(["dataset_label"] if labelled.get(row.incident_id) else []),
                ],
                alert_count=sum(len(found) for found in alerts.values()),
                assignee=case.assignee if case else None,
                verdict=case.verdict if case else None,
                upload_count=uploads.get(row.incident_id, 0),
                continues=(
                    ContinuedIncident(
                        incident_id=row.continues_incident_id, reason=row.continues_reason
                    )
                    if row.continues_incident_id
                    else None
                ),
                continued_by=continued_by[row.incident_id],
                incident=incident,
                entities=_entities(by_incident[row.incident_id]),
                recommended_scenario_id=(
                    ScenarioId(tracked.recommended_scenario_id)
                    if tracked is not None and tracked.recommended_scenario_id
                    else None
                ),
            )
        )
    return items


def _incident_row(session: Session, incident_id: str) -> IncidentRow:
    row = session.get(IncidentRow, incident_id)
    if row is None:
        raise _not_found(incident_id)
    return row


class IncidentSort(StrEnum):
    """`-` is descending. Ties go to the incident ID, so pages never overlap."""

    NEWEST = "-first_event_at"
    OLDEST = "first_event_at"
    LAST_ACTIVITY = "-last_event_at"
    HIGHEST_RISK = "-risk_score"
    LOWEST_RISK = "risk_score"


_SORTS = {
    IncidentSort.NEWEST: (IncidentRow.first_event_at.desc(),),
    IncidentSort.OLDEST: (IncidentRow.first_event_at,),
    IncidentSort.LAST_ACTIVITY: (IncidentRow.last_event_at.desc(),),
    IncidentSort.HIGHEST_RISK: (*RISK_ORDER, IncidentRow.last_event_at.desc()),
    IncidentSort.LOWEST_RISK: (*RISK_ORDER_REVERSED, IncidentRow.last_event_at.desc()),
}


# The engine owns the status; an incident it does not track yet is new.
_STATUS = func.coalesce(IncidentLifecycleRow.status, IncidentStatus.NEW.value)
_FINISHED = (IncidentStatus.RESOLVED.value, IncidentStatus.CLOSED.value)
_ANALYSIS = func.coalesce(
    IncidentRow.data["analysis_status"].as_string(), AnalysisStatus.NOT_STARTED.value
)
_LEVEL = func.coalesce(IncidentRow.risk_level, RiskLevelFilter.NOT_SCORED.value)


def _with_events_of(upload_id: str):
    """The incidents an upload started or added to."""
    return select(IncidentEventRow.incident_id).where(IncidentEventRow.upload_id == upload_id)


@router.get("/incidents", response_model=IncidentList)
def list_incidents(
    who: CurrentIdentity,
    upload_id: Annotated[str | None, Query(max_length=128)] = None,
    status: Annotated[list[IncidentStatus] | None, Query()] = None,
    risk_level: Annotated[list[RiskLevelFilter] | None, Query()] = None,
    q: Annotated[
        str | None,
        Query(max_length=200, description="Part of the ID or type, or an exact host, IP or user."),
    ] = None,
    owner: Annotated[
        Literal["mine", "nobody"] | None, Query(description="Whose work it is; default all.")
    ] = None,
    assignee: Annotated[str | None, Query(max_length=64)] = None,
    verdict: Annotated[list[Verdict] | None, Query()] = None,
    open_only: Annotated[bool, Query(description="Leave out resolved and closed.")] = False,
    analysis_status: Annotated[list[AnalysisStatus] | None, Query()] = None,
    hours: Annotated[
        int | None, Query(ge=1, le=24 * 366, description="With activity in the last hours.")
    ] = None,
    sort: IncidentSort = IncidentSort.NEWEST,
    limit: Annotated[int, Query(ge=1, le=MAX_INCIDENTS)] = MAX_INCIDENTS,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> IncidentList:
    """Filters, order, total and page are done by the database (P0-11)."""
    engine = get_engine()
    query = (
        select(IncidentRow)
        .outerjoin(
            IncidentLifecycleRow, IncidentLifecycleRow.incident_id == IncidentRow.incident_id
        )
        .outerjoin(IncidentCaseRow, IncidentCaseRow.incident_id == IncidentRow.incident_id)
    )
    if owner == "mine":
        query = query.where(IncidentCaseRow.assignee == who.user)
    elif owner == "nobody":
        query = query.where(IncidentCaseRow.assignee.is_(None))
    if assignee is not None:
        query = query.where(IncidentCaseRow.assignee == assignee)
    if verdict:
        query = query.where(IncidentCaseRow.verdict.in_([v.value for v in verdict]))
    if open_only:
        query = query.where(_STATUS.not_in(_FINISHED))
    if analysis_status:
        query = query.where(_ANALYSIS.in_([s.value for s in analysis_status]))
    if hours is not None:
        query = query.where(IncidentRow.last_event_at >= utcnow() - timedelta(hours=hours))
    if upload_id is not None:
        query = query.where(IncidentRow.incident_id.in_(_with_events_of(upload_id)))
    if status:
        query = query.where(_STATUS.in_([s.value for s in status]))
    if risk_level:
        query = query.where(_LEVEL.in_([v.value for v in risk_level]))
    if q and (wanted := q.strip()):
        names = or_(
            *(column == wanted for column in (EventRow.host, EventRow.src_ip, EventRow.user))
        )
        about = (
            select(IncidentEventRow.incident_id)
            .join(
                EventRow,
                (EventRow.upload_id == IncidentEventRow.upload_id)
                & (EventRow.event_id == IncidentEventRow.event_id),
            )
            .where(EventRow.suspicious, names)
        )
        query = query.where(
            or_(
                IncidentRow.incident_id.icontains(wanted, autoescape=True),
                IncidentRow.incident_type.icontains(wanted, autoescape=True),
                IncidentRow.incident_id.in_(about),
            )
        )
    with Session(engine) as session:
        total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
        page = query.order_by(*_SORTS[sort], IncidentRow.incident_id).limit(limit).offset(offset)
        rows = list(session.scalars(page))
    return IncidentList(items=_summaries(engine, rows), total=total, limit=limit, offset=offset)


@router.get("/incident-counts", response_model=IncidentCounts)
def incident_counts() -> IncidentCounts:
    """The numbers of the overview and configuration pages, right however many there are."""
    hour = func.date_trunc("hour", IncidentRow.first_event_at, "UTC")
    risk_version = IncidentRow.data[("risk", "config_version")].as_string()
    correlation_version = IncidentRow.data["correlation_config_version"].as_string()
    with Session(get_engine()) as session:

        def counts(key) -> list[tuple]:
            query = (
                select(key, func.count())
                .select_from(IncidentRow)
                .outerjoin(
                    IncidentLifecycleRow,
                    IncidentLifecycleRow.incident_id == IncidentRow.incident_id,
                )
                .group_by(key)
                .order_by(key)
            )
            return [(value, n) for value, n in session.execute(query) if value is not None]

        by_status, by_level = counts(_STATUS), counts(_LEVEL)
        by_hour, by_analysis = counts(hour), counts(_ANALYSIS)
        risk_versions, correlation_versions = counts(risk_version), counts(correlation_version)
        unassigned = session.scalar(
            select(func.count())
            .select_from(IncidentRow)
            .outerjoin(
                IncidentLifecycleRow, IncidentLifecycleRow.incident_id == IncidentRow.incident_id
            )
            .outerjoin(IncidentCaseRow, IncidentCaseRow.incident_id == IncidentRow.incident_id)
            .where(_STATUS.not_in(_FINISHED), IncidentCaseRow.assignee.is_(None))
        )
        verdicts = session.execute(
            select(IncidentCaseRow.verdict, func.count())
            .where(IncidentCaseRow.verdict.is_not(None))
            .group_by(IncidentCaseRow.verdict)
        ).all()
        severities = session.execute(
            select(AlertRow.severity, func.count()).group_by(AlertRow.severity)
        ).all()
    return IncidentCounts(
        total=sum(n for _, n in by_status),
        by_status={**dict.fromkeys(IncidentStatus, 0), **dict(by_status)},
        by_risk_level={**dict.fromkeys(RiskLevelFilter, 0), **dict(by_level)},
        by_hour=[HourCount(hour=start.astimezone(UTC), count=n) for start, n in by_hour],
        risk_config_versions=dict(risk_versions),
        correlation_config_versions=dict(correlation_versions),
        by_analysis_status={**dict.fromkeys(AnalysisStatus, 0), **dict(by_analysis)},
        unassigned_open=unassigned or 0,
        by_verdict={**dict.fromkeys([v.value for v in Verdict], 0), **dict(verdicts)},
        alerts_by_severity={**dict.fromkeys(Severity, 0), **dict(severities)},
    )


@router.get("/entity-risk", response_model=EntityRiskList)
def entity_risk_list(
    upload_id: Annotated[str | None, Query(max_length=128)] = None,
) -> EntityRiskList:
    """P3: the entity roll-up over the stored incidents (of one upload, if given). A read."""
    config = load_entity_risk_config()
    with Session(get_engine()) as session:
        query = select(IncidentRow).order_by(IncidentRow.last_event_at.desc())
        if upload_id is not None:
            query = query.where(IncidentRow.incident_id.in_(_with_events_of(upload_id)))
        rows = list(session.scalars(query.limit(MAX_INCIDENTS)))
        # Only flagged events count, and they are read one batch at a time (P0-11).
        flagged = session.scalars(
            select(EventRow.data)
            .join(
                IncidentEventRow,
                (EventRow.upload_id == IncidentEventRow.upload_id)
                & (EventRow.event_id == IncidentEventRow.event_id),
            )
            .where(
                IncidentEventRow.incident_id.in_([r.incident_id for r in rows]),
                IncidentEventRow.role == "flagged",
            )
            .execution_options(yield_per=1000)
        )
        report = entity_risk(
            [Incident.model_validate(r.data) for r in rows],
            (Event.model_validate(data) for data in flagged),
            config,
        )
    return entity_risk_answer(report, config)


def entity_risk_answer(report: EntityRiskReport, config: EntityRiskConfig) -> EntityRiskList:
    """The API shape of an entity roll-up report (also writes the docs/api example)."""
    return EntityRiskList(
        config_version=report.config_version,
        tactics_config_version=report.tactics_config_version,
        window_start=report.window_start,
        window_end=report.window_end,
        score_threshold=config.score_threshold,
        tactics_threshold=config.tactics_threshold,
        items=[
            EntityRiskItem(
                entity=item.entity,
                score=item.score,
                level=item.level,
                incident_count=item.incident_count,
                incidents=[EntityRiskIncident(incident_id=i, score=s) for i, s in item.incidents],
                tactics=item.tactics,
                flags=item.flags,
            )
            for item in report.items
        ],
    )


@router.get("/incidents/{incident_id}", response_model=IncidentSummary)
def get_incident(incident_id: str) -> IncidentSummary:
    engine = get_engine()
    with Session(engine) as session:
        row = _incident_row(session, incident_id)
    return _summaries(engine, [row])[0]


@router.get("/incidents/{incident_id}/events", response_model=IncidentEventList)
def incident_events(
    incident_id: str,
    raw_reader: RawReader,
    limit: Annotated[int, Query(ge=1, le=MAX_INCIDENT_EVENTS)] = MAX_INCIDENT_EVENTS,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> IncidentEventList:
    """The linked events by time, one page. Only the page is read from the database. They come
    without the raw text of the log, unless a reader who may see it asks."""
    linked = (EventRow.upload_id == IncidentEventRow.upload_id) & (
        EventRow.event_id == IncidentEventRow.event_id
    )
    of_incident = IncidentEventRow.incident_id == incident_id
    with Session(get_engine()) as session:
        _incident_row(session, incident_id)
        total = session.scalar(
            select(func.count()).select_from(IncidentEventRow).where(of_incident)
        )
        rows = session.execute(
            select(EventRow.data, IncidentEventRow.role, IncidentEventRow.link_keys)
            .join(IncidentEventRow, linked)
            .where(of_incident)
            .order_by(EventRow.timestamp, EventRow.event_id)
            .limit(limit)
            .offset(offset)
        ).all()
    events = [Event.model_validate(data) for data, _, _ in rows]
    if raw_reader is None:
        events = [event.without_raw_text() for event in events]
    elif events:
        audit_raw_view(raw_reader, {"events": len(events), "offset": offset}, incident_id)
    return IncidentEventList(
        items=[
            IncidentEventItem(event=event, role=role, link_keys=keys)
            for event, (_, role, keys) in zip(events, rows, strict=True)
        ],
        total=total or 0,
        limit=limit,
        offset=offset,
    )


class ConfidenceEvidence(BaseModel):
    """How the analysis confidence was reached (P0-01). Three separate judgements, never one
    number: how sure the detection is, how far the evidence supports the report, and the business
    risk, which is in the incident's risk and does not use the other two."""

    model_config = ConfigDict(extra="forbid")

    confidence: float | None
    basis: ConfidenceBasis | None = Field(
        description="Parts of the evidence confidence; null for reports stored before evidence-v1."
    )
    assets: list[RatedAsset] | None = Field(description="Register entries behind the latest score.")


@router.get("/incidents/{incident_id}/evaluation", response_model=ConfidenceEvidence)
def incident_evaluation(incident_id: str) -> ConfidenceEvidence:
    engine = get_engine()
    with Session(engine) as session:
        incident = Incident.model_validate(_incident_row(session, incident_id).data)
    scored = load_assessments(engine, incident_id)
    return ConfidenceEvidence(
        confidence=incident.confidence,
        basis=load_confidence_basis(engine, incident_id),
        assets=scored[-1]["assets"] if scored else None,
    )


@router.get("/incidents/{incident_id}/key-facts", response_model=IncidentKeyFacts)
def incident_key_facts(incident_id: str, response: EngineDep) -> IncidentKeyFacts:
    """Start, assets and indicators computed by code from the flagged events (P1); no model."""
    with Session(get_engine()) as session:
        row = _incident_row(session, incident_id)
        incident = Incident.model_validate(row.data)
        events = [
            Event.model_validate(data)
            for data in session.scalars(
                select(EventRow.data)
                .join(
                    IncidentEventRow,
                    (EventRow.upload_id == IncidentEventRow.upload_id)
                    & (EventRow.event_id == IncidentEventRow.event_id),
                )
                .where(IncidentEventRow.incident_id == incident_id)
            )
        ]
    # The engine's response.toml: the same internal networks C5 uses to pick targets.
    facts = key_facts(incident, events, response.config)
    return IncidentKeyFacts.model_validate(asdict(facts))


@router.get("/incidents/{incident_id}/events/{event_id}/original", response_model=OriginalRecord)
def original_record(incident_id: str, event_id: str, who: CurrentIdentity) -> OriginalRecord:
    """The uploaded line an event came from (FR-05). It is the raw record, not masked, so reading
    it is audited."""
    with Session(get_engine()) as session:
        _incident_row(session, incident_id)  # 404 for an unknown incident
        linked = session.get(IncidentEventRow, (incident_id, event_id))
        if linked is None:
            raise ApiException(
                404, ErrorCode.NOT_FOUND, f"Event {event_id} is not in incident {incident_id}."
            )
        # The event's own upload: an incident can grow over several files (one attack, one
        # incident), so it need not be the incident's first upload.
        upload_id = linked.upload_id
        data = session.scalar(
            select(EventRow.data).where(
                EventRow.upload_id == upload_id, EventRow.event_id == event_id
            )
        )
    event = Event.model_validate(data)
    path = get_settings().upload_dir / upload_id
    try:
        line = read_original(path, event.provenance.record_ref)
    except ValueError:
        # A fixture event's record_ref is its own ID, not a line of the uploaded file.
        raise ApiException(
            404,
            ErrorCode.ORIGINAL_NOT_AVAILABLE,
            "This event's record reference does not point at a line of the uploaded file.",
        ) from None
    except (OSError, LookupError):
        raise ApiException(
            404,
            ErrorCode.ORIGINAL_NOT_AVAILABLE,
            "The uploaded file for this event is no longer stored.",
        ) from None
    audit_raw_view(who, {"event_id": event_id}, incident_id)
    return OriginalRecord(
        event_id=event.event_id,
        record_ref=event.provenance.record_ref,
        source_file=event.provenance.source_file,
        line=line,
    )


@router.get("/incidents/{incident_id}/report", response_model=AnalysisReport)
def incident_report(incident_id: str) -> JSONResponse:
    """The incident's latest valid AI report, un-masked for the analyst's screen (C2-D7).

    The report is stored masked (AI1, migration 0006); only this answer carries real host, user
    and IP values, and the un-masked copy is never stored. 404 report_not_available until the
    analysis job (C1) has stored a valid report for the incident.

    When the report names a token (host-01 ...) that its package's stored masking map does not
    know, the token stays as it is and the answer carries `X-ICD-Report-Masked: 1` (C4-D1), so the
    panel can say that some names are shown as tokens.
    """
    engine = get_engine()
    with Session(engine) as session:
        _incident_row(session, incident_id)
    report = latest_report(engine, incident_id)
    if report is None:
        raise ApiException(
            404, ErrorCode.REPORT_NOT_AVAILABLE, "No AI report is stored for this incident yet."
        )
    masking_map = load_masking_map(engine, report.evidence_package_id, report.incident_id)
    shown = unmask_report(report, masking_map)
    body = shown.model_dump(mode="json")
    headers = {REPORT_MASKED_HEADER: "1"} if _still_masked(shown) else None
    return JSONResponse(body, headers=headers)


REPORT_MASKED_HEADER = "X-ICD-Report-Masked"


def _still_masked(report: AnalysisReport) -> bool:
    """True when a text field still holds a masking token after un-masking."""
    texts = [report.summary, report.attack_type or "", report.uncertainty,
             report.impact or "", report.risk_justification or "",
             *(s.description for s in report.sequence or []),
             *(f.statement for f in report.findings),
             *(report.weaknesses or []), *report.recommendations]  # fmt: skip
    return any(MASKED_TOKEN.search(text) for text in texts)


@router.get("/incidents/{incident_id}/audit", response_model=AuditTrail)
def incident_audit(incident_id: str, response: EngineDep) -> AuditTrail:
    with Session(get_engine()) as session:
        _incident_row(session, incident_id)
    return AuditTrail(items=response.audit_trail(incident_id))


@router.get("/response-windows/{incident_id}", response_model=ResponseWindow)
def response_window(incident_id: str, response: EngineDep) -> JSONResponse:
    view = response.window_of(incident_id)
    if view is None:
        raise ApiException(
            404, ErrorCode.NOT_FOUND, f"Incident {incident_id} has no response window."
        )
    # C5's own JSON, with millisecond times as spec section 7 asks (the model drops ".000").
    body = view.as_json()
    ResponseWindow.model_validate(body)
    return JSONResponse(body)


@router.get("/incidents/{incident_id}/containments", response_model=ContainmentList)
def incident_containments(incident_id: str, response: EngineDep) -> ContainmentList:
    """Simulated IP blocks the incident started or extended, with their planned end (P2)."""
    with Session(get_engine()) as session:
        _incident_row(session, incident_id)
    return ContainmentList(
        items=[
            SimulatedContainment.model_validate(asdict(c))
            for c in response.containments_of(incident_id)
        ]
    )


@router.get("/scenarios", response_model=ScenarioCatalogue)
def scenario_catalogue(response: EngineDep) -> ScenarioCatalogue:
    """P6: the simulated catalogue v0 with impact and how each scenario is reverted (display)."""
    meta = load_scenario_meta()
    return ScenarioCatalogue(
        config_version=response.config.config_version,
        meta_version=meta.config_version,
        items=[
            ScenarioItem(
                scenario_id=scenario.scenario_id,
                title=scenario.title,
                automatic=scenario.automatic,
                needs=sorted(scenario.needs),
                impact=meta.scenarios[scenario.scenario_id].impact,
                reversible=meta.scenarios[scenario.scenario_id].reversible,
                revert=meta.scenarios[scenario.scenario_id].revert,
            )
            for scenario in sorted(response.config.scenarios.values(), key=lambda s: s.scenario_id)
        ],
    )


RECENT_LIMIT = 200


@router.get("/decisions/recent", response_model=RecentDecisionList)
def recent_decisions(
    response: EngineDep, hours: Annotated[int, Query(ge=1, le=168)] = 72
) -> RecentDecisionList:
    """P6: analyst decisions and system selections of the last hours, newest first (audit)."""
    until = response.clock.now()
    since = until - timedelta(hours=hours)
    with Session(get_engine()) as session:
        rows = session.scalars(
            select(AuditRow)
            .where(
                AuditRow.event_type.in_(
                    [AuditEventType.DECISION_RECORDED.value, AuditEventType.SCENARIO_SELECTED.value]
                ),
                AuditRow.occurred_at >= since,
                AuditRow.occurred_at <= until,
            )
            .order_by(AuditRow.seq.desc())
            .limit(RECENT_LIMIT)
        ).all()
    items = []
    for row in rows:
        details = row.details or {}
        system = row.event_type == AuditEventType.SCENARIO_SELECTED.value
        items.append(
            RecentDecision(
                record_id=row.record_id,
                incident_id=row.incident_id,
                occurred_at=row.occurred_at,
                by="system" if system else "analyst",
                actor=row.actor,
                actor_role=row.actor_role,
                decision="system_selection" if system else details.get("decision"),
                scenario_id=details.get("scenario_id"),
                comment=None if system else details.get("comment"),
            )
        )
    return RecentDecisionList(hours=hours, since=since, until=until, items=items)


# ---- decisions -------------------------------------------------------------------------------


# ---- notifications (S8-D8) -------------------------------------------------------------------


@router.get("/notifications", response_model=NotificationList)
def notifications(
    after: Annotated[str | None, Query(max_length=128)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> NotificationList:
    """C5's notification.sent audit records of every incident, newest first (spec T03, T09,
    T11). A read of C5's audit table only. With `after`, only records written after that one;
    an unknown `after` (for example after a database reset) is ignored."""
    with Session(get_engine()) as session:
        query = select(AuditRow).where(AuditRow.event_type == AuditEventType.NOTIFICATION_SENT)
        if after is not None:
            seen = session.scalar(select(AuditRow.seq).where(AuditRow.record_id == after))
            if seen is not None:
                query = query.where(AuditRow.seq > seen)
        rows = session.scalars(query.order_by(AuditRow.seq.desc()).limit(limit))
        items = [
            AuditRecord(
                record_id=row.record_id,
                occurred_at=row.occurred_at,
                event_type=row.event_type,
                actor=row.actor,
                actor_role=row.actor_role,
                incident_id=row.incident_id,
                result=row.result,
                simulated=row.simulated,
                details=row.details,
            )
            for row in rows
        ]
    return NotificationList(items=items)


# How a refusal of C5's engine reads over HTTP. WRONG_STATE is split by whether a decision exists.
_REFUSALS = {
    RefusalReason.NOT_AUTHORIZED: (403, ErrorCode.NOT_AUTHORIZED),
    RefusalReason.UNKNOWN_INCIDENT: (404, ErrorCode.NOT_FOUND),
    RefusalReason.WINDOW_EXPIRED: (409, ErrorCode.WINDOW_EXPIRED),
    RefusalReason.WINDOW_MISMATCH: (409, ErrorCode.WINDOW_MISMATCH),
    RefusalReason.WINDOW_OPEN: (409, ErrorCode.WINDOW_OPEN),
    RefusalReason.NO_RECOMMENDATION: (422, ErrorCode.VALIDATION_ERROR),
    RefusalReason.SCENARIO_MISMATCH: (422, ErrorCode.VALIDATION_ERROR),
    RefusalReason.SCENARIO_REQUIRED: (422, ErrorCode.VALIDATION_ERROR),
    RefusalReason.REQUIRED_DATA_MISSING: (422, ErrorCode.VALIDATION_ERROR),
    RefusalReason.COMMENT_REQUIRED: (422, ErrorCode.VALIDATION_ERROR),
}


def _latest_decision(response: ResponseEngine, incident_id: str) -> DecisionRecord | None:
    trail = response.audit_trail(incident_id)
    recorded = [r for r in trail if r.event_type == AuditEventType.DECISION_RECORDED]
    if not recorded:
        return None
    record = recorded[-1]
    details = record.details
    actions = [
        a
        for a in response.actions_of(incident_id)
        if a.decided_at is not None and a.decided_at == record.occurred_at
    ]
    status = response.status_of(incident_id)
    return DecisionRecord(
        incident_id=incident_id,
        window_id=details.get("window_id"),
        decision=details["decision"],
        scenario_id=details.get("scenario_id"),
        comment=details.get("comment"),
        decided_by=record.actor,
        decided_at=record.occurred_at,
        incident_status=status,
        action=actions[-1] if actions else None,
    )


@router.get("/incidents/{incident_id}/decision", response_model=DecisionRecord)
def get_decision(incident_id: str, response: EngineDep) -> DecisionRecord:
    with Session(get_engine()) as session:
        _incident_row(session, incident_id)
    decision = _latest_decision(response, incident_id)
    if decision is None:
        raise ApiException(
            404, ErrorCode.NOT_FOUND, f"No decision is recorded for incident {incident_id}."
        )
    return decision


@router.post("/incidents/{incident_id}/decisions", status_code=201, response_model=DecisionRecord)
def post_decision(
    incident_id: str, body: DecisionRequest, response: EngineDep, who: CurrentIdentity
) -> DecisionRecord:
    with Session(get_engine()) as session:
        _incident_row(session, incident_id)
    if body.decision.value == "reject" and body.scenario_id is not None:
        raise ApiException(422, ErrorCode.VALIDATION_ERROR, "A reject takes no scenario_id.")
    try:
        response.decide(
            incident_id,
            EngineDecision(body.decision.value),
            actor=who.user,
            role=who.role,
            scenario_id=body.scenario_id,
            comment=body.comment,
            window_id=body.window_id,
        )
    except DecisionRefused as refused:
        if refused.reason == RefusalReason.WRONG_STATE:
            decided = _latest_decision(response, incident_id) is not None
            status, code = (
                409,
                (ErrorCode.ALREADY_DECIDED if decided else ErrorCode.NOT_AWAITING_DECISION),
            )
        else:
            status, code = _REFUSALS.get(refused.reason, (409, ErrorCode.VALIDATION_ERROR))
        raise ApiException(
            status, code, refused.message[:1].upper() + refused.message[1:] + "."
        ) from None
    except TransitionRefused:
        raise ApiException(
            409, ErrorCode.NOT_AWAITING_DECISION, "The incident is not awaiting a decision."
        ) from None
    decision = _latest_decision(response, incident_id)
    assert decision is not None
    return decision


class CloseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    comment: Annotated[str, Field(max_length=2000)] | None = None
    verdict: Verdict | None = Field(
        default=None,
        description="Needed when none is recorded yet; the comment is then its reason.",
    )


@router.post("/incidents/{incident_id}/close", response_model=IncidentSummary)
def close_incident(
    incident_id: str,
    response: EngineDep,
    who: CurrentIdentity,
    body: CloseRequest | None = None,
) -> IncidentSummary:
    """T13: a person confirms that a resolved incident is finished, and says what it was."""
    engine = get_engine()
    comment = (body.comment or "").strip() if body else ""
    verdict = body.verdict if body else None
    with Session(engine) as session:
        row = _incident_row(session, incident_id)
        case = session.get(IncidentCaseRow, incident_id)
    if response.status_of(incident_id) == IncidentStatus.RESOLVED:
        if verdict is None and (case is None or case.verdict is None):
            raise ApiException(
                422, ErrorCode.VERDICT_REQUIRED, "Record a verdict before closing the incident."
            )
        if verdict is not None and not comment:
            raise ApiException(
                422, ErrorCode.VALIDATION_ERROR, "Say in the comment why you chose the verdict."
            )

    def record(session: Session, now: datetime) -> None:
        if verdict is not None:
            write_verdict(session, incident_id, verdict, comment, now, who)

    try:
        response.close(
            incident_id, actor=who.user, role=who.role, comment=comment or None, also=record
        )
    except (TransitionRefused, KeyError):
        raise ApiException(
            409, ErrorCode.NOT_RESOLVED, "Only a resolved incident can be closed."
        ) from None
    return _summaries(engine, [row])[0]


# ---- WebSocket: response-window events for the countdown (spec section 7, S8-D3) -----------

# How often the server reads the window. The countdown itself runs from deadline_at and
# server_time, so this only sets how soon a decision or an expiry reaches the page.
POLL_SECONDS = 0.5
SESSION_CHECK_SECONDS = 5.0  # a socket is closed this soon after its session ends


def _window_events(previous: WindowView | None, current: WindowView | None) -> list[dict]:
    """The response_window.* events between two reads of the same incident's latest window."""
    if current is None:
        return []
    now = current.as_json()
    base = {"incident_id": now["incident_id"], "window_id": now["window_id"]}
    fresh = previous is None or previous.window_id != current.window_id
    events = []
    if current.status == "open" and (fresh or previous.status != "open"):
        events.append(
            {
                "type": "response_window.opened",
                **base,
                "started_at": now["started_at"],
                "deadline_at": now["deadline_at"],
                "server_time": now["server_time"],
                "recommended_scenario_id": now["recommended_scenario_id"],
            }
        )
    elif current.status != "open" and not fresh and previous.status == "open":
        events.append(
            {"type": f"response_window.{current.status}", **base, "server_time": now["server_time"]}
        )
    return events


@router.websocket("/ws/response-windows")
async def window_socket(
    websocket: WebSocket,
    response: EngineDep,
    incident_id: Annotated[str, Query(min_length=1, max_length=128)],
) -> None:
    await websocket.accept()
    # A window already closed when the page connects is read over REST, not replayed here.
    previous = await run_in_threadpool(response.window_of, incident_id)
    if previous is not None and previous.status == "open":
        for event in _window_events(None, previous):
            await websocket.send_json(event)
    checked = time.monotonic()
    try:
        while True:
            try:
                # Waits POLL_SECONDS, and notices at once when the page goes away.
                await asyncio.wait_for(websocket.receive_text(), timeout=POLL_SECONDS)
            except TimeoutError:
                pass
            if time.monotonic() - checked >= SESSION_CHECK_SECONDS:
                checked = time.monotonic()
                if not await run_in_threadpool(still_allowed, websocket, Permission.READ_INCIDENTS):
                    await websocket.close(POLICY_VIOLATION, "The session ended.")
                    return
            current = await run_in_threadpool(response.window_of, incident_id)
            for event in _window_events(previous, current):
                await websocket.send_json(event)
            previous = current or previous
    except WebSocketDisconnect:
        return


# ---- re-run the AI analysis (C1, decision F8) --------------------------------------------------


class AnalysisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    force: bool = Field(
        default=False,
        description="Skip the report cache and call the model again (AI1 step 11).",
    )


@router.post("/incidents/{incident_id}/analysis", status_code=202, response_model=JobAccepted)
def queue_incident_analysis(
    incident_id: str,
    http_response: Response,
    who: CurrentIdentity,
    body: AnalysisRequest | None = None,
) -> JobAccepted:
    """Queue an AI analysis of a stored incident. The ingest job already queues one for every
    incident; this is for a re-run (for example after the model became reachable again).
    An analysis already queued or running for the incident is returned instead of a new one."""
    engine = get_engine()
    with Session(engine) as session:
        _incident_row(session, incident_id)
    job, created = queue_analysis(
        engine,
        incident_id,
        force=bool(body and body.force),
        now=utcnow(),
        max_attempts=get_settings().job_max_attempts,
    )
    if created:
        with Session(engine) as session, session.begin():
            append_audit(
                session,
                utcnow(),
                AuditEventType.ANALYSIS_REQUESTED,
                {"job_id": job.job_id, "force": bool(body and body.force)},
                incident_id=incident_id,
                actor=who.user,
                role=who.role,
            )
    status_url = f"/jobs/{job.job_id}"
    http_response.headers["Location"] = status_url
    return JobAccepted(job_id=job.job_id, status_url=status_url)
