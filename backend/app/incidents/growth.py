"""Incidents that grow (P1): an attack that arrives in several files is one incident.

Only the live log sources work this way; a labelled dataset keeps one set of incidents per upload,
so an evaluation run never depends on what else is stored.

An upload is compared with the stored incidents of its source around it in time. Its suspicious
events join an open incident, or start a new one (`correlation.engine.extend` has the rules). An
incident is open while nobody has decided anything about it: no decision, no action, no verdict.
After that it never changes, and related events start a new incident that names it.

Everything is written in the transaction that marks the job as done. A job that fails or is tried
again has therefore never touched an incident, and nothing has to be taken back.
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import ColumnElement, exists, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.audit.log import append_audit, lock_audit
from app.cases.models import IncidentCaseRow
from app.contracts import AuditEventType, Event, EventRole, Incident, IncidentStatus, RiskLevel
from app.correlation.config import CorrelationConfig, load_config
from app.correlation.engine import HeldIncident, extend, incident_type_for
from app.correlation.keys import key_values, key_values_of
from app.correlation.risk import RiskConfig, score_incidents
from app.incidents.models import IncidentEventRow, IncidentRow
from app.incidents.store import (
    _STREAM_ROWS,
    _chunks,
    _record_assessments,
    _register,
    _snapshots,
    link_rows,
    risk_key,
    write_incidents,
)
from app.jobs.queue import unfinished_uploads
from app.models import EventRow, UploadRow
from app.response.engine import ResponseEngine
from app.response.models import IncidentLifecycleRow, StatusHistoryRow

# The way of an incident that nobody has decided on: created, analysed, waiting, handed over.
_UNDECIDED_STATES = (
    IncidentStatus.NEW,
    IncidentStatus.UNDER_ANALYSIS,
    IncidentStatus.AWAITING_HUMAN_DECISION,
    IncidentStatus.ESCALATED,
)
_UNDECIDED_STEPS = ("T01", "T02", "T03", "T04", "T05", "T09", "T17", "T19")
_LEVELS = (RiskLevel.LOW, RiskLevel.MEDIUM, RiskLevel.HIGH)


@dataclass(frozen=True)
class _Plan:
    states: dict[str, bool]  # every stored incident around the upload: is it open
    grown: list[Incident] = field(default_factory=list)
    before: dict[str, Incident] = field(default_factory=dict)
    new: list[Incident] = field(default_factory=list)
    continues: dict[str, tuple[str, str]] = field(default_factory=dict)
    homes: dict[str, str] = field(default_factory=dict)  # event -> the upload that holds it
    assets: dict[str, list[dict]] = field(default_factory=dict)
    config_version: str = ""


def _reach(config: CorrelationConfig) -> timedelta:
    return max(config.window, config.escalated_window)


def undecided() -> ColumnElement[bool]:
    """Nobody has decided anything about the incident. The query must also hold its lifecycle row
    and its case row, by outer joins."""
    decided = exists().where(
        StatusHistoryRow.incident_id == IncidentRow.incident_id,
        StatusHistoryRow.transition_id.not_in(_UNDECIDED_STEPS),
    )
    return (
        func.coalesce(IncidentLifecycleRow.status, IncidentStatus.NEW.value).in_(
            [s.value for s in _UNDECIDED_STATES]
        )
        & ~decided
        & IncidentCaseRow.verdict.is_(None)
    )


def _states(session: Session, upload_id: str, dataset_id: str, reach: timedelta) -> dict[str, bool]:
    """The stored incidents of the source that an event of this upload could be related to."""
    first, last = session.execute(
        select(func.min(EventRow.timestamp), func.max(EventRow.timestamp)).where(
            EventRow.upload_id == upload_id, EventRow.suspicious
        )
    ).one()
    if first is None:
        return {}
    rows = session.execute(
        select(IncidentRow.incident_id, undecided())
        .join(UploadRow, UploadRow.upload_id == IncidentRow.upload_id)
        .outerjoin(
            IncidentLifecycleRow, IncidentLifecycleRow.incident_id == IncidentRow.incident_id
        )
        .outerjoin(IncidentCaseRow, IncidentCaseRow.incident_id == IncidentRow.incident_id)
        .where(
            UploadRow.dataset_id == dataset_id,
            IncidentRow.upload_id != upload_id,
            IncidentRow.last_event_at >= first - reach,
            IncidentRow.first_event_at <= last + reach,
        )
        .order_by(IncidentRow.first_event_at, IncidentRow.incident_id)
    )
    return {incident_id: bool(value) for incident_id, value in rows}


def _stored_incidents(
    session: Session, ids: Sequence[str]
) -> tuple[dict[str, Incident], dict[str, list[Event]], dict[str, str]]:
    """The incidents, their flagged events, and the upload of each of those events."""
    incidents, events, homes = {}, defaultdict(list), {}
    for chunk in _chunks(ids):
        for data in session.scalars(
            select(IncidentRow.data).where(IncidentRow.incident_id.in_(chunk))
        ):
            incident = Incident.model_validate(data)
            incidents[incident.incident_id] = incident
        for incident_id, upload_id, data in session.execute(
            select(IncidentEventRow.incident_id, EventRow.upload_id, EventRow.data)
            .join(
                EventRow,
                (EventRow.upload_id == IncidentEventRow.upload_id)
                & (EventRow.event_id == IncidentEventRow.event_id),
            )
            .where(IncidentEventRow.incident_id.in_(chunk), IncidentEventRow.role == "flagged")
        ):
            event = Event.model_validate(data)
            events[incident_id].append(event)
            homes[event.event_id] = upload_id
    return incidents, events, homes


def _context(
    session: Session,
    upload_id: str,
    dataset_id: str,
    flagged: Sequence[Event],
    config: CorrelationConfig,
) -> tuple[list[Event], dict[str, str]]:
    """Unflagged events near the new flagged ones that share a key value with them and are in no
    incident yet, also those that an earlier upload stored."""
    wanted = {value for event in flagged for value in key_values(event, config)}
    if not wanted:
        return [], {}
    linked = exists().where(
        IncidentEventRow.upload_id == EventRow.upload_id,
        IncidentEventRow.event_id == EventRow.event_id,
    )
    keys = select(
        EventRow.upload_id,
        EventRow.event_id,
        EventRow.host,
        EventRow.src_ip,
        EventRow.dst_ip,
        EventRow.user,
    ).where(
        EventRow.dataset_id == dataset_id,
        ~EventRow.suspicious,
        EventRow.timestamp >= min(e.timestamp for e in flagged) - config.window,
        EventRow.timestamp <= max(e.timestamp for e in flagged) + config.window,
        (EventRow.upload_id == upload_id) | EventRow.upload_id.not_in(unfinished_uploads()),
        ~linked,
    )
    homes = {
        event_id: home
        for home, event_id, *fields in session.execute(
            keys.execution_options(yield_per=_STREAM_ROWS)
        )
        if not wanted.isdisjoint(key_values_of(*fields, config))
    }
    by_upload: dict[str, list[str]] = defaultdict(list)
    for event_id, home in homes.items():
        by_upload[home].append(event_id)
    events = [
        Event.model_validate(data)
        for home, ids in by_upload.items()
        for chunk in _chunks(ids)
        for data in session.scalars(
            select(EventRow.data).where(EventRow.upload_id == home, EventRow.event_id.in_(chunk))
        )
    ]
    return events, homes


def _plan(
    session: Session,
    upload_id: str,
    dataset_id: str,
    now: datetime,
    config: CorrelationConfig,
    risk: RiskConfig | None,
) -> _Plan:
    """What the upload changes. Reads only."""
    states = _states(session, upload_id, dataset_id, _reach(config))
    fresh = [
        Event.model_validate(data)
        for data in session.scalars(
            select(EventRow.data).where(EventRow.upload_id == upload_id, EventRow.suspicious)
        )
    ]
    if not fresh:
        return _Plan(states)
    stored, flagged_of, homes = _stored_incidents(session, list(states))
    context, context_homes = _context(session, upload_id, dataset_id, fresh, config)
    homes |= context_homes | {e.event_id: upload_id for e in fresh}
    held = [
        HeldIncident(i, is_open, len(stored[i].events), tuple(flagged_of[i]))
        for i, is_open in states.items()
    ]
    result = extend([*fresh, *context], held, config, now, scope=upload_id)

    by_id = {e.event_id: e for e in (*fresh, *context)}
    by_id |= {e.event_id: e for found in flagged_of.values() for e in found}
    grown = []
    for incident_id, links in result.joined.items():
        before = stored[incident_id]
        all_links = [*before.events, *links]
        flagged = [by_id[k.event_id] for k in all_links if k.role == EventRole.FLAGGED]
        times = [by_id[k.event_id].timestamp for k in links]
        grown.append(
            before.model_copy(
                update={
                    "events": all_links,
                    "first_event_at": min(before.first_event_at, *times),
                    "last_event_at": max(before.last_event_at, *times),
                    "incident_type": incident_type_for(flagged, config),
                    "updated_at": max(now, before.updated_at),
                    "correlation_config_version": config.config_version,
                }
            )
        )
    register = _register(session, list(by_id.values()))
    scored = score_incidents(
        [*grown, *result.incidents], by_id.values(), now, risk, config, register=register
    )
    return _Plan(
        states=states,
        grown=[i for i in scored if i.incident_id in result.joined],
        before={i: stored[i] for i in result.joined},
        new=[i for i in scored if i.incident_id not in result.joined],
        continues={i: (other, why.value) for i, (other, why) in result.continues.items()},
        homes=homes,
        assets=_snapshots(scored, list(by_id.values()), register),
        config_version=config.config_version,
    )


def _level(incident: Incident) -> int:
    return -1 if incident.risk is None else _LEVELS.index(incident.risk.level)


class Growth:
    """The plan is made before the job's last transaction, because it reads many events. `apply`
    writes it, and makes it again when a person decided about one of the incidents meanwhile."""

    def __init__(
        self,
        session: Session,
        upload_id: str,
        dataset_id: str,
        now: datetime,
        response: ResponseEngine,
        config: CorrelationConfig | None = None,
        risk: RiskConfig | None = None,
    ) -> None:
        self.upload_id, self.dataset_id, self.now = upload_id, dataset_id, now
        self.response, self.config, self.risk = response, config or load_config(), risk
        self.plan = self._make(session)

    def _make(self, session: Session) -> _Plan:
        return _plan(session, self.upload_id, self.dataset_id, self.now, self.config, self.risk)

    def apply(self, session: Session) -> list[str]:
        """Returns the incidents that the upload started or added to, highest risk first."""
        # Every decision, verdict and status change takes this lock too, so what is open stays open
        # until this transaction ends.
        lock_audit(session)
        reach = _reach(self.config)
        if _states(session, self.upload_id, self.dataset_id, reach) != self.plan.states:
            self.plan = self._make(session)
        plan = self.plan
        write_incidents(
            session, self.upload_id, plan.new, plan.config_version, plan.assets, plan.homes
        )
        for incident_id, (other, reason) in plan.continues.items():
            row = session.get_one(IncidentRow, incident_id)
            row.continues_incident_id, row.continues_reason = other, reason
        for incident in plan.grown:
            self._grow(session, incident, plan)
        _record_assessments(session, self.upload_id, plan.grown, plan.assets)
        changed = sorted(
            [*plan.grown, *plan.new],
            key=lambda i: (*risk_key(i), i.first_event_at, i.incident_id),
        )
        return [i.incident_id for i in changed]

    def _grow(self, session: Session, incident: Incident, plan: _Plan) -> None:
        before = plan.before[incident.incident_id]
        row = session.scalars(
            select(IncidentRow)
            .where(IncidentRow.incident_id == incident.incident_id)
            .with_for_update()
        ).one()
        # An analysis may have ended since the plan was made: its fields are the row's.
        current = Incident.model_validate(row.data)
        changes = ("events", "first_event_at", "last_event_at", "incident_type", "risk",
                   "correlation_config_version")  # fmt: skip
        merged = Incident.model_validate(
            current.model_dump()
            | {name: incident.model_dump()[name] for name in changes}
            | {"updated_at": max(self.now, current.updated_at)}
        )
        row.data = merged.model_dump(mode="json")
        row.incident_type = merged.incident_type
        row.first_event_at, row.last_event_at = merged.first_event_at, merged.last_event_at
        row.updated_at = merged.updated_at
        row.correlation_config_version = plan.config_version
        if merged.risk is not None:
            row.risk_score, row.risk_level = merged.risk.score, merged.risk.level.value
        links = merged.events[len(before.events) :]
        session.execute(insert(IncidentEventRow), link_rows(merged.incident_id, links, plan.homes))
        suspicious = sum(link.role == EventRole.FLAGGED for link in links)
        details = {
            "change": "related events joined",
            "upload_id": self.upload_id,
            "suspicious_events_added": suspicious,
            "context_events_added": len(links) - suspicious,
            "events_total": len(merged.events),
            "previous_risk_score": before.risk.score if before.risk else None,
            "risk_score": merged.risk.score if merged.risk else None,
            "previous_risk_level": before.risk.level.value if before.risk else None,
            "risk_level": merged.risk.level.value if merged.risk else None,
        }
        append_audit(
            session,
            self.now,
            AuditEventType.INCIDENT_UPDATED,
            details,
            incident_id=merged.incident_id,
        )
        if _level(merged) > _level(before):
            self.response.look_again(session, merged.incident_id)
