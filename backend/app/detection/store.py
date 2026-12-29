"""Detection over one stored upload: read its events, mark the suspicious ones, store the alerts.

A log that is sent in pieces is judged as one, in whatever order the pieces arrive: the events of
the same source that other uploads stored, from one rule window before this upload's first event to
one after its last, are read too. They can complete an alert (five failures yesterday at midnight,
the sign-in today), but they are never changed.
"""

from collections.abc import Sequence
from datetime import datetime, timedelta

from sqlalchemy import Engine, case, func, insert, select, update
from sqlalchemy.orm import Session

from app.api.schemas import LIVE_SOURCES
from app.contracts import Event
from app.detection.engine import Detector, Finding, detections_by_event
from app.detection.models import AlertEventRow, AlertRow
from app.detection.rules import RuleSet
from app.incidents.models import IncidentEventRow
from app.jobs.errors import JobLost
from app.jobs.queue import holds, unfinished_uploads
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


def _is_new(session: Session, finding: Finding, home: dict[str, str]) -> bool:
    """Whether this upload adds something: an event that matched, or the earlier events that make
    a match of another upload suspicious, unless the same rule has reported that match already."""
    if any(h.event_id not in home for h in finding.hits):
        return True
    if all(h.event_id in home for h in finding.before):
        return False
    ids = [h.event_id for h in finding.hits]
    reported: set[str] = set()
    for start in range(0, len(ids), _ROWS):
        reported.update(
            session.scalars(
                select(AlertEventRow.event_id)
                .join(AlertRow, AlertRow.alert_id == AlertEventRow.alert_id)
                .where(
                    AlertRow.rule_id == finding.detection.rule_id,
                    AlertEventRow.role == "match",
                    AlertEventRow.event_id.in_(ids[start : start + _ROWS]),
                )
            )
        )
    return any(h.event_id not in reported for h in finding.hits)


def detect_upload(
    engine: Engine,
    upload_id: str,
    dataset_id: str,
    now: datetime,
    owner: tuple[str, str] | None = None,
    rules: RuleSet | None = None,
) -> int:
    """Judge the stored events of one upload. Returns the number of alerts."""
    if rules is None:
        from app.soc.detections import enabled_rules

        with Session(engine) as session:
            rules = enabled_rules(session)
    detector = Detector(rules, dataset_id)
    if not detector.rules and dataset_id not in rules.source_findings:
        return 0
    home: dict[str, str] = {}  # event -> the other upload that holds it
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
            others = select(EventRow.upload_id, EventRow.data).where(
                EventRow.dataset_id == dataset_id,
                EventRow.upload_id != upload_id,
                EventRow.timestamp >= first - reach,
                EventRow.timestamp <= last + reach,
                EventRow.upload_id.not_in(unfinished_uploads()),
            )
            for other, data in session.execute(others.execution_options(yield_per=_ROWS)):
                event = Event.model_validate(data).model_copy(update={"detections": []})
                home[event.event_id] = other
                detector.add(event)

        findings = [f for f in detector.findings() if _is_new(session, f, home)]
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


def link_alerts(
    session: Session, upload_id: str, incident_ids: Sequence[str] | None = None
) -> None:
    """Give every alert of a correlated upload the incident that holds most of its events. The
    events that matched decide; those before them only when no match is in an incident here.
    `incident_ids`: the incidents that this upload started or added to; without it, those that
    hold events of the upload."""
    matched = func.sum(case((AlertEventRow.role == "match", 1), else_=0))
    votes = (
        select(
            AlertEventRow.alert_id,
            IncidentEventRow.incident_id,
            func.row_number()
            .over(
                partition_by=AlertEventRow.alert_id,
                order_by=(matched.desc(), func.count().desc(), IncidentEventRow.incident_id),
            )
            .label("place"),
        )
        .join(
            IncidentEventRow,
            (IncidentEventRow.upload_id == AlertEventRow.upload_id)
            & (IncidentEventRow.event_id == AlertEventRow.event_id),
        )
        .where(
            IncidentEventRow.upload_id == upload_id
            if incident_ids is None
            else IncidentEventRow.incident_id.in_(incident_ids)
        )
        .group_by(AlertEventRow.alert_id, IncidentEventRow.incident_id)
        .subquery()
    )
    session.execute(
        update(AlertRow)
        .where(
            AlertRow.upload_id == upload_id,
            AlertRow.alert_id == votes.c.alert_id,
            votes.c.place == 1,
        )
        .values(incident_id=votes.c.incident_id)
        .execution_options(synchronize_session=False)
    )
