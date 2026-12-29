"""Alerts and the detection rules behind them. Reads only: an alert is the record of what a rule
or a source tool found, so nobody edits it. The work happens on its incident."""

from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import Field
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.api.errors import ApiException
from app.api.schemas import DatasetSource, ErrorCode
from app.auth.access import RawReader, audit_raw_view
from app.contracts import Event, IncidentStatus, Severity
from app.contracts.common import Id, NonEmptyStr, UtcDatetime, _Contract
from app.contracts.event import SEVERITY_ORDER
from app.db import get_engine
from app.detection.models import AlertEventRow, AlertRow
from app.detection.rules import Rule, active_rules
from app.jobs.queue import utcnow
from app.models import EventRow, UploadRow
from app.response.models import IncidentLifecycleRow
from app.soc.detections import active_entries, expected_condition, explained_by

router = APIRouter()

MAX_ALERTS = 200
SHOWN_EVENTS = 200
Count = Annotated[int, Field(ge=0)]
FindingSource = Literal["icd_rule", "source_tool"]


class Alert(_Contract):
    """One thing that a rule or a source tool found, over one or many events."""

    alert_id: Id
    title: NonEmptyStr
    severity: Severity
    confidence: float = Field(ge=0, le=1, description="How far the rule is trusted; not a rate.")
    source: FindingSource
    rule_id: Id
    rule_version: NonEmptyStr
    rules_config_version: NonEmptyStr
    attack_type: NonEmptyStr | None
    technique_id: NonEmptyStr | None
    entities: dict[str, str] = Field(description="What the events share, for example src_ip.")
    event_count: Count = Field(
        description="How often it happened; a line that says 'repeated 20 times' counts as 20."
    )
    first_event_at: UtcDatetime
    last_event_at: UtcDatetime
    created_at: UtcDatetime
    upload_id: Id
    dataset_id: DatasetSource
    incident_id: Id | None = Field(description="Null only when no incident holds its events.")
    incident_status: IncidentStatus | None
    expected_by: int | None = Field(
        default=None, description="The entry of expected activity that explains it, if any."
    )


class AlertList(_Contract):
    items: list[Alert]
    total: Count = Field(description="Alerts that match the filters, on every page together.")
    by_severity: dict[Severity, Count] = Field(description="Of the matching alerts.")
    expected: Count = Field(description="Matching alerts that are marked as expected activity.")
    limit: Count
    offset: Count


class AlertEvent(_Contract):
    event: Event
    role: Literal["match", "before"] = Field(
        description="match: it raised the alert. before: an earlier event that the rule needed."
    )


class AlertGuidance(_Contract):
    description: NonEmptyStr
    false_positives: NonEmptyStr
    advice: NonEmptyStr


class AlertDetail(_Contract):
    alert: Alert
    guidance: AlertGuidance | None = Field(
        description="From the rule; null for a source tool, or when the rule has changed since."
    )
    events: list[AlertEvent] = Field(description="By time, at most the first 200.")
    linked_event_count: Count


class DetectionRule(_Contract):
    rule_id: Id
    version: int
    title: NonEmptyStr
    description: NonEmptyStr
    sources: list[NonEmptyStr]
    severity: Severity
    confidence: float
    attack_type: NonEmptyStr
    technique_id: NonEmptyStr
    window_minutes: int
    min_events: int
    false_positives: NonEmptyStr
    advice: NonEmptyStr
    alert_count: Count
    last_alert_at: UtcDatetime | None


class RuleCatalogue(_Contract):
    config_version: NonEmptyStr
    sha256: NonEmptyStr = Field(description="Of the rule file, recorded with every alert.")
    items: list[DetectionRule]


def _query():
    return (
        select(AlertRow, UploadRow.dataset_id, IncidentLifecycleRow.status)
        .join(UploadRow, UploadRow.upload_id == AlertRow.upload_id)
        .outerjoin(IncidentLifecycleRow, IncidentLifecycleRow.incident_id == AlertRow.incident_id)
    )


def to_alert(
    row: AlertRow, dataset_id: str, status: str | None, expected_by: int | None = None
) -> Alert:
    names = set(Alert.model_fields) - {"dataset_id", "incident_status", "expected_by"}
    if status is None and row.incident_id is not None:
        status = IncidentStatus.NEW.value  # the engine does not track it yet
    return Alert(
        **{name: getattr(row, name) for name in names},
        dataset_id=dataset_id,
        incident_status=status,
        expected_by=expected_by,
    )


def alert_counts_for_incident():
    """The condition of alerts_of_incident, for a query that joins alerts and event links."""
    from app.incidents.models import IncidentEventRow

    return or_(
        AlertRow.upload_id == IncidentEventRow.upload_id,
        AlertRow.incident_id == IncidentEventRow.incident_id,
    )


def alerts_of_incident(session: Session, incident_id: str) -> list[Alert]:
    """Every alert that is linked to the incident, and those of the uploads behind its events with a
    match in it, also when they are linked to another part of a split group. An alert of a later
    upload that only looks back at these events belongs to that upload's incident, which the
    related incidents show."""
    from app.incidents.models import IncidentEventRow

    ids = (
        select(AlertEventRow.alert_id)
        .join(
            IncidentEventRow,
            (IncidentEventRow.upload_id == AlertEventRow.upload_id)
            & (IncidentEventRow.event_id == AlertEventRow.event_id),
        )
        .join(AlertRow, AlertRow.alert_id == AlertEventRow.alert_id)
        .where(
            IncidentEventRow.incident_id == incident_id,
            alert_counts_for_incident(),
            AlertEventRow.role == "match",
        )
    )
    query = _query().where(AlertRow.alert_id.in_(ids))
    rows = session.execute(query.order_by(AlertRow.first_event_at, AlertRow.alert_id)).all()
    return [to_alert(*row) for row in rows]


@router.get("/alerts", response_model=AlertList)
def list_alerts(
    severity: Annotated[list[Severity] | None, Query()] = None,
    source: FindingSource | None = None,
    dataset_id: DatasetSource | None = None,
    rule_id: Annotated[str | None, Query(max_length=128)] = None,
    upload_id: Annotated[str | None, Query(max_length=128)] = None,
    incident_id: Annotated[str | None, Query(max_length=128)] = None,
    q: Annotated[
        str | None, Query(max_length=200, description="Part of the title, or an exact entity.")
    ] = None,
    hours: Annotated[int | None, Query(ge=1, le=24 * 366, description="Of the last hours.")] = None,
    technique: Annotated[str | None, Query(max_length=16)] = None,
    expected: Annotated[
        bool | None, Query(description="Only, or without, alerts marked as expected activity.")
    ] = None,
    sort: Literal["newest", "severity"] = "newest",
    limit: Annotated[int, Query(ge=1, le=MAX_ALERTS)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AlertList:
    query = _query()
    if severity:
        query = query.where(AlertRow.severity.in_([s.value for s in severity]))
    if source is not None:
        query = query.where(AlertRow.source == source)
    if dataset_id is not None:
        query = query.where(UploadRow.dataset_id == dataset_id.value)
    for column, value in (
        (AlertRow.rule_id, rule_id),
        (AlertRow.upload_id, upload_id),
        (AlertRow.incident_id, incident_id),
        (AlertRow.technique_id, technique),
    ):
        if value is not None:
            query = query.where(column == value)
    if q and (text := q.strip()):
        query = query.where(
            or_(
                AlertRow.title.icontains(text, autoescape=True),
                AlertRow.alert_id == text,
                *(AlertRow.entities[name].astext == text for name in ("host", "src_ip", "user")),
            )
        )
    if hours is not None:
        query = query.where(AlertRow.last_event_at >= utcnow() - timedelta(hours=hours))
    newest = (AlertRow.last_event_at.desc(), AlertRow.alert_id)
    rank = case({s.value: n for n, s in enumerate(SEVERITY_ORDER)}, value=AlertRow.severity)
    order = newest if sort == "newest" else (rank, *newest)
    with Session(get_engine()) as session:
        entries = active_entries(session)
        marked = expected_condition(entries)
        if expected is not None:
            query = query.where(marked if expected else ~marked)
        found = query.subquery()
        explained = session.scalar(select(func.count()).select_from(query.where(marked).subquery()))
        counts = dict(
            session.execute(select(found.c.severity, func.count()).group_by(found.c.severity)).all()
        )
        rows = session.execute(query.order_by(*order).limit(limit).offset(offset)).all()
    return AlertList(
        items=[to_alert(*row, explained_by(row[0], entries)) for row in rows],
        total=sum(counts.values()),
        by_severity={s: counts.get(s.value, 0) for s in SEVERITY_ORDER},
        expected=explained or 0,
        limit=limit,
        offset=offset,
    )


def _guidance(alert: AlertRow) -> AlertGuidance | None:
    rule: Rule | None = next((r for r in active_rules().rules if r.id == alert.rule_id), None)
    if rule is None or alert.source != "icd_rule" or str(rule.version) != alert.rule_version:
        return None
    return AlertGuidance(
        description=rule.description, false_positives=rule.false_positives, advice=rule.advice
    )


@router.get("/alerts/{alert_id}", response_model=AlertDetail)
def get_alert(alert_id: str, raw_reader: RawReader) -> AlertDetail:
    """The events come without the raw text of the log, unless a reader who may see it asks."""
    with Session(get_engine()) as session:
        found = session.execute(_query().where(AlertRow.alert_id == alert_id)).first()
        if found is None:
            raise ApiException(404, ErrorCode.NOT_FOUND, f"No alert with ID {alert_id} exists.")
        linked = AlertEventRow.alert_id == alert_id
        expected_by = explained_by(found[0], active_entries(session))
        total = session.scalar(select(func.count()).select_from(AlertEventRow).where(linked))
        rows = session.execute(
            select(EventRow.data, AlertEventRow.role)
            .join(
                AlertEventRow,
                (AlertEventRow.upload_id == EventRow.upload_id)
                & (AlertEventRow.event_id == EventRow.event_id),
            )
            .where(linked)
            .order_by(EventRow.timestamp, EventRow.event_id)
            .limit(SHOWN_EVENTS)
        ).all()
    events = [(Event.model_validate(data), role) for data, role in rows]
    if raw_reader is None:
        events = [(event.without_raw_text(), role) for event, role in events]
    elif events:
        audit_raw_view(
            raw_reader, {"alert_id": alert_id, "events": len(events)}, found[0].incident_id
        )
    return AlertDetail(
        alert=to_alert(*found, expected_by),
        guidance=_guidance(found[0]),
        events=[AlertEvent(event=event, role=role) for event, role in events],
        linked_event_count=total or 0,
    )


@router.get("/detection/rules", response_model=RuleCatalogue)
def detection_rules() -> RuleCatalogue:
    rules = active_rules()
    with Session(get_engine()) as session:
        raised = {
            rule_id: (count, last)
            for rule_id, count, last in session.execute(
                select(AlertRow.rule_id, func.count(), func.max(AlertRow.last_event_at))
                .where(AlertRow.source == "icd_rule")
                .group_by(AlertRow.rule_id)
            )
        }
    return RuleCatalogue(
        config_version=rules.config_version,
        sha256=rules.sha256,
        items=[
            DetectionRule(
                rule_id=rule.id,
                version=rule.version,
                title=rule.title,
                description=rule.description,
                sources=rule.sources,
                severity=rule.severity,
                confidence=rule.confidence,
                attack_type=rules.techniques[rule.technique],
                technique_id=rule.technique,
                window_minutes=rule.window_minutes,
                min_events=rule.after.min_events + 1 if rule.after else rule.min_events,
                false_positives=rule.false_positives,
                advice=rule.advice,
                alert_count=raised.get(rule.id, (0, None))[0],
                last_alert_at=raised.get(rule.id, (0, None))[1],
            )
            for rule in rules.rules
        ],
    )
