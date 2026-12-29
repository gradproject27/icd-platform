"""Detection over one stored upload: read its events, mark the suspicious ones, store the alerts.

A log that is sent in pieces is judged as one: the events of the same source that were stored
earlier, from one rule window before this upload's first event, are read too. They can complete an
alert (five failures yesterday at midnight, the sign-in today), but they are never changed.
"""

from datetime import datetime, timedelta

from sqlalchemy import Engine, func, insert, select, update
from sqlalchemy.orm import Session

from app.api.schemas import LIVE_SOURCES
from app.contracts import Event
from app.detection.engine import Detector, Finding, detections_by_event
from app.detection.models import AlertEventRow, AlertRow
from app.detection.rules import RuleSet, active_rules
from app.incidents.models import IncidentEventRow
from app.jobs.errors import JobLost
from app.jobs.queue import holds
from app.models import EventRow

_ROWS = 2000
_LIVE = frozenset(s.value for s in LIVE_SOURCES)


def _alert_row(
    upload_id: str, finding: Finding, rules: RuleSet, now: datetime
) -> dict[str, object]:
    d = finding.detection
    return {
        "alert_id": finding.alert_id(upload_id),
        "upload_id": upload_id,
        "rule_id": d.rule_id,
        "rule_version": d.rule_version,
        "rules_config_version": rules.config_version,
        "rules_sha256": rules.sha256,
        "source": d.source,
        "title": d.title,
        "severity": d.severity.value,
        "confidence": d.confidence,
        "attack_type": d.attack_type,
        "technique_id": d.technique_id,
        "entities": dict(finding.group),
        "event_count": finding.event_count,
        "first_event_at": finding.hits[0].timestamp,
        "last_event_at": finding.hits[-1].timestamp,
        "created_at": now,
    }


def detect_upload(
    engine: Engine,
    upload_id: str,
    dataset_id: str,
    now: datetime,
    owner: tuple[str, str] | None = None,
    rules: RuleSet | None = None,
) -> int:
    """Judge the stored events of one upload. Returns the number of alerts."""
    rules = rules or active_rules()
    detector = Detector(rules, dataset_id)
    if not detector.rules and dataset_id not in rules.source_findings:
        return 0
    home: dict[str, str] = {}  # event -> the earlier upload that holds it
    with Session(engine) as session:
        mine = EventRow.upload_id == upload_id
        first, last = session.execute(
            select(func.min(EventRow.timestamp), func.max(EventRow.timestamp)).where(mine)
        ).one()
        if first is None:
            return 0
        for data in session.scalars(
            select(EventRow.data).where(mine).execution_options(yield_per=_ROWS)
        ):
            detector.add(Event.model_validate(data))
        if dataset_id in _LIVE and detector.rules:
            reach = timedelta(minutes=max(r.window_minutes for r in detector.rules))
            earlier = select(EventRow.upload_id, EventRow.data).where(
                EventRow.dataset_id == dataset_id,
                EventRow.upload_id != upload_id,
                EventRow.timestamp >= first - reach,
                EventRow.timestamp <= last,
            )
            for other, data in session.execute(earlier.execution_options(yield_per=_ROWS)):
                event = Event.model_validate(data).model_copy(update={"detections": []})
                home[event.event_id] = other
                detector.add(event)

    findings = [f for f in detector.findings() if any(h.event_id not in home for h in f.hits)]
    found = {k: v for k, v in detections_by_event(findings).items() if k not in home}
    links = [
        {
            "alert_id": finding.alert_id(upload_id),
            "upload_id": home.get(hit.event_id, upload_id),
            "event_id": hit.event_id,
            "role": role,
        }
        for finding in findings
        for role, hits in (("match", finding.hits), ("before", finding.before))
        for hit in hits
    ]
    with Session(engine) as session, session.begin():
        if owner is not None and not holds(session.connection(), *owner):
            raise JobLost
        ids = sorted(found)
        for start in range(0, len(ids), _ROWS):
            rows = session.execute(
                select(EventRow.event_id, EventRow.data).where(
                    EventRow.upload_id == upload_id,
                    EventRow.event_id.in_(ids[start : start + _ROWS]),
                )
            ).all()
            for event_id, data in rows:
                event = Event.model_validate(data)
                judged = event.model_copy(
                    update={"detections": [*event.detections, *found[event_id]]}
                )
                session.execute(
                    update(EventRow)
                    .where(EventRow.upload_id == upload_id, EventRow.event_id == event_id)
                    .values(suspicious=True, data=judged.model_dump(mode="json"))
                )
        if findings:
            session.execute(
                insert(AlertRow), [_alert_row(upload_id, f, rules, now) for f in findings]
            )
            session.execute(insert(AlertEventRow), links)
    return len(findings)


def link_alerts(engine: Engine, upload_id: str) -> None:
    """Give every alert of a correlated upload the incident that holds most of its events."""
    votes = (
        select(
            AlertEventRow.alert_id,
            IncidentEventRow.incident_id,
            func.row_number()
            .over(
                partition_by=AlertEventRow.alert_id,
                order_by=(func.count().desc(), IncidentEventRow.incident_id),
            )
            .label("place"),
        )
        .join(
            IncidentEventRow,
            (IncidentEventRow.upload_id == AlertEventRow.upload_id)
            & (IncidentEventRow.event_id == AlertEventRow.event_id),
        )
        .where(AlertEventRow.role == "match", IncidentEventRow.upload_id == upload_id)
        .group_by(AlertEventRow.alert_id, IncidentEventRow.incident_id)
        .subquery()
    )
    with engine.begin() as connection:
        connection.execute(
            update(AlertRow)
            .where(
                AlertRow.upload_id == upload_id,
                AlertRow.alert_id == votes.c.alert_id,
                votes.c.place == 1,
            )
            .values(incident_id=votes.c.incident_id)
        )
