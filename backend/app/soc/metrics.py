"""Figures about the platform and the work. Every one is counted from stored rows when it is asked
for; what has not happened is null, never zero, so that "not measured" cannot look like "good"."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import median
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analysis.models import AnalysisReportRow
from app.api.schemas import DatasetSource, JobKind, JobState
from app.auth.access import CurrentIdentity
from app.cases.models import IncidentCaseRow
from app.cases.store import Verdict
from app.contracts import AuditEventType, IncidentStatus, RiskLevel
from app.contracts.common import Id, NonEmptyStr, UtcDatetime, _Contract
from app.db import get_engine
from app.detection.models import AlertRow
from app.incidents.models import IncidentRow
from app.incidents.store import RISK_ORDER
from app.jobs.queue import utcnow
from app.models import EventRow, JobRow, QuarantineRow, UploadRow
from app.response.models import AuditRow, IncidentLifecycleRow, StatusHistoryRow
from app.soc.common import FINISHED, Count, Hours, change, invalid, since
from app.soc.models import SlaTargetRow

router = APIRouter()

Seconds = Annotated[float, Field(ge=0)]
_DONE = (
    IncidentStatus.RESPONSE_IN_PROGRESS.value,
    IncidentStatus.RESOLVED.value,
    IncidentStatus.CLOSED.value,
)


def percentile(values: list[float], share: float) -> float | None:
    """The nearest-rank percentile: always a value that was measured."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, -(-int(share * 100) * len(ordered) // 100) - 1)]


# ---- pipeline --------------------------------------------------------------------------------


class SourceFigures(_Contract):
    dataset_id: DatasetSource
    uploads: Count
    events: Count
    last_upload_at: UtcDatetime
    last_event_at: UtcDatetime | None


class JobFigures(_Contract):
    kind: JobKind
    queued: Count
    running: Count
    done: Count
    failed: Count
    median_seconds: Seconds | None
    p95_seconds: Seconds | None
    oldest_queued_at: UtcDatetime | None


class ReasonCount(_Contract):
    reason: NonEmptyStr
    count: Count


class ModelFigures(_Contract):
    generated_by: NonEmptyStr
    model_id: str | None
    reports: Count


class OperationsFigures(_Contract):
    """Whether the pipeline works. Of the uploads that arrived in the window."""

    since: UtcDatetime | None
    uploads: Count
    events: Count
    suspicious_events: Count
    alerts: Count
    incidents: Count
    decided: Count
    rejected: list[ReasonCount] = Field(description="Records that were not accepted, by reason.")
    sources: list[SourceFigures]
    jobs: list[JobFigures]
    failures: list[ReasonCount] = Field(description="Failed jobs by error code.")
    models: list[ModelFigures] = Field(description="Who wrote the analysis reports.")


@router.get("/metrics/operations", response_model=OperationsFigures)
def operations(hours: Hours = None) -> OperationsFigures:
    first = since(hours)
    uploads = select(UploadRow.upload_id)
    if first is not None:
        uploads = uploads.where(UploadRow.received_at >= first)
    of_uploads = EventRow.upload_id.in_(uploads)

    def created(column) -> list:
        return [] if first is None else [column >= first]

    with Session(get_engine()) as session:

        def count(query) -> int:
            return session.scalar(query) or 0

        per_source = {
            dataset: (events, suspicious, last)
            for dataset, events, suspicious, last in session.execute(
                select(
                    EventRow.dataset_id,
                    func.count(),
                    func.count().filter(EventRow.suspicious),
                    func.max(EventRow.timestamp),
                )
                .where(of_uploads)
                .group_by(EventRow.dataset_id)
            )
        }
        sources = [
            SourceFigures(
                dataset_id=dataset,
                uploads=number,
                events=per_source.get(dataset, (0, 0, None))[0],
                last_upload_at=last,
                last_event_at=per_source.get(dataset, (0, 0, None))[2],
            )
            for dataset, number, last in session.execute(
                select(UploadRow.dataset_id, func.count(), func.max(UploadRow.received_at))
                .where(UploadRow.upload_id.in_(uploads))
                .group_by(UploadRow.dataset_id)
                .order_by(func.max(UploadRow.received_at).desc())
            )
        ]
        states: dict[str, Counter[str]] = defaultdict(Counter)
        took: dict[str, list[float]] = defaultdict(list)
        waiting: dict[str, datetime] = {}
        failures: Counter[str] = Counter()
        for job in session.execute(
            select(
                JobRow.kind, JobRow.state, JobRow.created_at, JobRow.started_at,
                JobRow.finished_at, JobRow.error_code,
            ).where(*created(JobRow.created_at))
        ):  # fmt: skip
            states[job.kind][job.state] += 1
            if job.state == JobState.DONE and job.started_at and job.finished_at:
                took[job.kind].append((job.finished_at - job.started_at).total_seconds())
            if job.state == JobState.QUEUED:
                waiting[job.kind] = min(job.created_at, waiting.get(job.kind, job.created_at))
            if job.state == JobState.FAILED:
                failures[job.error_code or "unknown"] += 1
        jobs = [
            JobFigures(
                kind=kind,
                queued=states[kind.value][JobState.QUEUED],
                running=states[kind.value][JobState.RUNNING],
                done=states[kind.value][JobState.DONE],
                failed=states[kind.value][JobState.FAILED],
                median_seconds=median(took[kind.value]) if took[kind.value] else None,
                p95_seconds=percentile(took[kind.value], 0.95),
                oldest_queued_at=waiting.get(kind.value),
            )
            for kind in JobKind
        ]
        rejected = session.execute(
            select(QuarantineRow.reason_code, func.count())
            .where(QuarantineRow.upload_id.in_(uploads))
            .group_by(QuarantineRow.reason_code)
            .order_by(func.count().desc())
        ).all()
        decided = (
            select(func.count(func.distinct(StatusHistoryRow.incident_id)))
            .join(IncidentRow, IncidentRow.incident_id == StatusHistoryRow.incident_id)
            .where(StatusHistoryRow.new_status.in_(_DONE), *created(IncidentRow.created_at))
        )
        return OperationsFigures(
            since=first,
            uploads=count(select(func.count()).select_from(uploads.subquery())),
            events=sum(v[0] for v in per_source.values()),
            suspicious_events=sum(v[1] for v in per_source.values()),
            alerts=count(
                select(func.count()).select_from(AlertRow).where(*created(AlertRow.created_at))
            ),
            incidents=count(
                select(func.count())
                .select_from(IncidentRow)
                .where(*created(IncidentRow.created_at))
            ),
            decided=count(decided),
            rejected=[ReasonCount(reason=r, count=n) for r, n in rejected],
            sources=sources,
            jobs=jobs,
            failures=[ReasonCount(reason=r, count=n) for r, n in failures.most_common()],
            models=[
                ModelFigures(generated_by=by, model_id=model, reports=n)
                for by, model, n in session.execute(
                    select(AnalysisReportRow.generated_by, AnalysisReportRow.model_id, func.count())
                    .where(*created(AnalysisReportRow.created_at))
                    .group_by(AnalysisReportRow.generated_by, AnalysisReportRow.model_id)
                    .order_by(func.count().desc())
                )
            ],
        )


# ---- the clock of every incident -------------------------------------------------------------


@dataclass(frozen=True)
class Clock:
    """When a person took the incident and when it was decided, by the audit trail and history."""

    incident_id: str
    incident_type: str | None
    level: str | None
    status: str
    assignee: str | None
    verdict: str | None
    created_at: datetime
    taken_at: datetime | None
    decided_at: datetime | None

    @property
    def open(self) -> bool:
        return self.status not in FINISHED


def clocks(session: Session, first: datetime | None = None) -> list[Clock]:
    # Taking a decision is taking the incident, also when nobody pressed "Assign to me".
    human = (AuditEventType.CASE_ASSIGNED.value, AuditEventType.DECISION_RECORDED.value)
    taken = (
        select(AuditRow.incident_id, func.min(AuditRow.occurred_at).label("at"))
        .where(
            AuditRow.event_type.in_(human),
            AuditRow.result == "success",
            AuditRow.actor != "system",
        )
        .group_by(AuditRow.incident_id)
        .subquery()
    )
    decided = (
        select(StatusHistoryRow.incident_id, func.min(StatusHistoryRow.changed_at).label("at"))
        .where(StatusHistoryRow.new_status.in_(_DONE))
        .group_by(StatusHistoryRow.incident_id)
        .subquery()
    )
    query = (
        select(
            IncidentRow.incident_id,
            IncidentRow.incident_type,
            IncidentRow.risk_level,
            func.coalesce(IncidentLifecycleRow.status, IncidentStatus.NEW.value),
            IncidentCaseRow.assignee,
            IncidentCaseRow.verdict,
            IncidentRow.created_at,
            taken.c.at,
            decided.c.at,
        )
        .outerjoin(
            IncidentLifecycleRow, IncidentLifecycleRow.incident_id == IncidentRow.incident_id
        )
        .outerjoin(IncidentCaseRow, IncidentCaseRow.incident_id == IncidentRow.incident_id)
        .outerjoin(taken, taken.c.incident_id == IncidentRow.incident_id)
        .outerjoin(decided, decided.c.incident_id == IncidentRow.incident_id)
    )
    if first is not None:
        query = query.where(IncidentRow.created_at >= first)
    return [Clock(*row) for row in session.execute(query)]


def _seconds(start: datetime, end: datetime | None) -> float | None:
    return None if end is None else max(0.0, (end - start).total_seconds())


def _median(values: list[float | None]) -> float | None:
    known = [v for v in values if v is not None]
    return median(known) if known else None


# ---- insights --------------------------------------------------------------------------------


class NamedCount(_Contract):
    name: NonEmptyStr
    count: Count


class DayCount(_Contract):
    day: NonEmptyStr = Field(description="YYYY-MM-DD, UTC.")
    alerts: Count
    incidents: Count


class InsightFigures(_Contract):
    since: UtcDatetime | None
    alerts: Count
    incidents: Count
    verdicts: dict[Verdict, Count]
    decided: Count
    median_take_seconds: Seconds | None
    median_decide_seconds: Seconds | None
    decisions: list[NamedCount] = Field(description="What people decided about proposals.")
    incident_types: list[NamedCount]
    days: list[DayCount] = Field(description="By the time ICD received them, at most 60 days.")


@router.get("/metrics/insights", response_model=InsightFigures)
def insights(hours: Hours = None) -> InsightFigures:
    first = since(hours)
    with Session(get_engine()) as session:
        rows = clocks(session, first)
        window = [] if first is None else [AlertRow.created_at >= first]
        day = func.to_char(func.timezone("UTC", AlertRow.created_at), "YYYY-MM-DD")
        alert_days = dict(
            session.execute(select(day, func.count()).where(*window).group_by(day)).all()
        )
        when = [] if first is None else [AuditRow.occurred_at >= first]
        kind = AuditRow.details["decision"].astext
        decisions = session.execute(
            select(kind, func.count())
            .where(
                AuditRow.event_type == AuditEventType.DECISION_RECORDED.value,
                AuditRow.result == "success",
                *when,
            )
            .group_by(kind)
            .order_by(func.count().desc())
        ).all()
    incident_days = Counter(r.created_at.strftime("%Y-%m-%d") for r in rows)
    verdicts = Counter(r.verdict for r in rows if r.verdict)
    return InsightFigures(
        since=first,
        alerts=sum(alert_days.values()),
        incidents=len(rows),
        verdicts={v: verdicts.get(v.value, 0) for v in Verdict},
        decided=sum(1 for r in rows if r.decided_at),
        median_take_seconds=_median([_seconds(r.created_at, r.taken_at) for r in rows]),
        median_decide_seconds=_median([_seconds(r.created_at, r.decided_at) for r in rows]),
        decisions=[NamedCount(name=name or "unknown", count=n) for name, n in decisions],
        incident_types=[
            NamedCount(name=name, count=n)
            for name, n in Counter(r.incident_type or "Unknown" for r in rows).most_common(8)
        ],
        days=[
            DayCount(day=d, alerts=alert_days.get(d, 0), incidents=incident_days.get(d, 0))
            for d in sorted({*alert_days, *incident_days})[-60:]
        ],
    )


# ---- service targets -------------------------------------------------------------------------

# Proposed defaults, in minutes: (somebody takes it, somebody decides). A manager can change them.
DEFAULT_TARGETS = {
    RiskLevel.HIGH: (30, 240),
    RiskLevel.MEDIUM: (240, 1440),
    RiskLevel.LOW: (1440, 4320),
}
# Detect, contain, recover. Like the ones above, a start that the team changes, not a standard.
RESPONSE_TARGETS = {
    RiskLevel.HIGH: (60, 240, 1440),
    RiskLevel.MEDIUM: (240, 1440, 4320),
    RiskLevel.LOW: (1440, 4320, 10080),
}


Minutes = Annotated[int, Field(ge=1, le=60 * 24 * 90)]


class SlaTarget(_Contract):
    level: RiskLevel
    take_minutes: Minutes
    decide_minutes: Minutes
    detect_minutes: Minutes | None = Field(default=None, description="null keeps the target.")
    contain_minutes: Minutes | None = None
    recover_minutes: Minutes | None = None


class SlaTargetState(SlaTarget):
    changed_by: str | None = Field(description="Null: ICD's default.")
    changed_at: UtcDatetime | None


class SlaLevel(_Contract):
    target: SlaTargetState
    incidents: Count
    taken_in_time: Count
    taken_late: Count
    decided_in_time: Count
    decided_late: Count
    waiting: Count = Field(description="Undecided, and still inside the target.")
    overdue: Count = Field(description="Undecided, and past the target.")


class SlaIncident(_Contract):
    incident_id: Id
    incident_type: str | None
    level: RiskLevel
    assignee: str | None
    created_at: UtcDatetime
    due_at: UtcDatetime = Field(description="The next target: to take it, or to decide it.")
    waits_for: Literal["take", "decide"]
    overdue: bool


class SlaReport(_Contract):
    """The clock starts when ICD creates the incident, not when the log line was written."""

    levels: list[SlaLevel]
    open: list[SlaIncident] = Field(description="Undecided incidents, most urgent first.")
    unscored: Count = Field(description="Incidents without a risk level have no target.")


class SlaTargets(_Contract):
    items: list[SlaTarget] = Field(min_length=1, max_length=3)


def targets(session: Session) -> dict[str, SlaTargetState]:
    stored = {row.level: row for row in session.scalars(select(SlaTargetRow))}
    found = {}
    for level, (take, decide) in DEFAULT_TARGETS.items():
        row = stored.get(level.value)
        names = ("detect_minutes", "contain_minutes", "recover_minutes")
        response = {
            name: (getattr(row, name) if row else None) or default
            for name, default in zip(names, RESPONSE_TARGETS[level], strict=True)
        }
        found[level.value] = SlaTargetState(
            level=level,
            take_minutes=row.take_minutes if row else take,
            decide_minutes=row.decide_minutes if row else decide,
            **response,
            changed_by=row.changed_by if row else None,
            changed_at=row.changed_at if row else None,
        )
    return found


def _due(row: Clock, target: SlaTargetState) -> tuple[Literal["take", "decide"], datetime]:
    if row.taken_at is None:
        return "take", row.created_at + timedelta(minutes=target.take_minutes)
    return "decide", row.created_at + timedelta(minutes=target.decide_minutes)


def sla_report(session: Session, first: datetime | None, now: datetime) -> SlaReport:
    rows = clocks(session, first)
    levels, waiting = [], []
    for level, target in targets(session).items():
        mine = [r for r in rows if r.level == level]
        take, decide = target.take_minutes * 60, target.decide_minutes * 60
        taken = [s for r in mine if (s := _seconds(r.created_at, r.taken_at)) is not None]
        decided = [s for r in mine if (s := _seconds(r.created_at, r.decided_at)) is not None]
        late = 0
        for r in mine:
            if r.decided_at is not None or not r.open:
                continue
            step, due = _due(r, target)
            overdue = now > due
            late += now > r.created_at + timedelta(seconds=decide)
            waiting.append(
                SlaIncident(
                    incident_id=r.incident_id,
                    incident_type=r.incident_type,
                    level=level,
                    assignee=r.assignee,
                    created_at=r.created_at,
                    due_at=due,
                    waits_for=step,
                    overdue=overdue,
                )
            )
        undecided = sum(1 for r in mine if r.decided_at is None and r.open)
        levels.append(
            SlaLevel(
                target=target,
                incidents=len(mine),
                taken_in_time=sum(1 for s in taken if s <= take),
                taken_late=sum(1 for s in taken if s > take),
                decided_in_time=sum(1 for s in decided if s <= decide),
                decided_late=sum(1 for s in decided if s > decide),
                waiting=undecided - late,
                overdue=late,
            )
        )
    return SlaReport(
        levels=levels,
        open=sorted(waiting, key=lambda i: (i.due_at, i.incident_id))[:200],
        unscored=sum(1 for r in rows if r.level is None),
    )


@router.get("/sla", response_model=SlaReport)
def get_sla(hours: Hours = None) -> SlaReport:
    with Session(get_engine()) as session:
        return sla_report(session, since(hours), utcnow())


@router.put("/sla/targets", response_model=SlaReport)
def set_targets(body: SlaTargets, who: CurrentIdentity) -> SlaReport:
    """A target measures the team. It never changes the response window or any decision."""

    if any(item.take_minutes > item.decide_minutes for item in body.items):
        raise invalid("An incident is taken before it is decided: the first target is shorter.")

    def work(session: Session, now):
        have = targets(session)
        changed = {}
        for item in body.items:
            old = have[item.level.value]
            values = {
                name: value
                for name, value in item.model_dump(exclude={"level"}).items()
                if value is not None and value != getattr(old, name)
            }
            final = {**old.model_dump(), **values}
            if final["contain_minutes"] > final["recover_minutes"]:
                raise invalid("An attack is contained before the work is restored.")
            if not values:
                continue
            row = session.get(SlaTargetRow, item.level.value) or SlaTargetRow(
                level=item.level,
                take_minutes=old.take_minutes,
                decide_minutes=old.decide_minutes,
            )
            for name, value in values.items():
                setattr(row, name, value)
                changed[f"{item.level.value}_{name}"] = value
            row.changed_by, row.changed_at = who.user, now
            session.add(row)
        return None, changed or None

    change(who, AuditEventType.SLA_TARGETS_CHANGED, work)
    return get_sla()


# ---- team ------------------------------------------------------------------------------------


class MemberFigures(_Contract):
    user: NonEmptyStr
    open: Count
    overdue: Count
    decided: Count = Field(description="Decisions that this person recorded in the window.")
    verdicts: Count
    notes: Count


class TeamFigures(_Contract):
    """Shows how the work is spread, so that it can be shared better. It ranks nobody."""

    members: list[MemberFigures]
    without_owner: Count


@router.get("/metrics/team", response_model=TeamFigures)
def team(hours: Hours = None) -> TeamFigures:
    from app.auth.models import UserRow
    from app.auth.permissions import MATRIX, Permission

    first, now = since(hours), utcnow()
    kinds = {
        AuditEventType.DECISION_RECORDED.value: "decided",
        AuditEventType.CASE_VERDICT_RECORDED.value: "verdicts",
        AuditEventType.CASE_NOTE_ADDED.value: "notes",
    }
    with Session(get_engine()) as session:
        roles = [role.value for role in MATRIX[Permission.WORK_CASES]]
        names = set(
            session.scalars(
                select(UserRow.username).where(UserRow.role.in_(roles), ~UserRow.disabled)
            )
        )
        rows = [r for r in clocks(session) if r.open]
        goal = targets(session)
        when = [] if first is None else [AuditRow.occurred_at >= first]
        done: dict[str, Counter[str]] = defaultdict(Counter)
        for actor, event_type, count in session.execute(
            select(AuditRow.actor, AuditRow.event_type, func.count())
            .where(AuditRow.event_type.in_(kinds), AuditRow.result == "success", *when)
            .group_by(AuditRow.actor, AuditRow.event_type)
        ):
            done[actor][kinds[event_type]] += count
    names |= {r.assignee for r in rows if r.assignee}
    late = Counter(
        r.assignee
        for r in rows
        if r.level and r.decided_at is None and _due(r, goal[r.level])[1] < now
    )
    held = Counter(r.assignee for r in rows)
    return TeamFigures(
        members=[
            MemberFigures(
                user=name,
                open=held[name],
                overdue=late[name],
                **{k: done[name][k] for k in ("decided", "verdicts", "notes")},
            )
            for name in sorted(names)
        ],
        without_owner=held[None],
    )


# ---- digest ----------------------------------------------------------------------------------


class DigestIncident(_Contract):
    incident_id: Id
    incident_type: str | None
    level: RiskLevel | None
    status: IncidentStatus
    score: int | None


class Digest(_Contract):
    """One period for people who do not use ICD. No host, account or address is named."""

    start: UtcDatetime
    end: UtcDatetime
    events: Count
    alerts: Count
    incidents: Count
    incidents_before: Count = Field(description="In the period of the same length before it.")
    by_level: dict[str, Count]
    verdicts: dict[Verdict, Count]
    open: Count
    overdue: Count
    median_decide_seconds: Seconds | None
    simulated_actions: Count
    top_types: list[NamedCount]
    notable: list[DigestIncident] = Field(description="The highest risk scores of the period.")


@router.get("/reports/digest", response_model=Digest)
def digest(days: Annotated[int, Query(ge=1, le=92)] = 7) -> Digest:
    end = utcnow()
    start = end - timedelta(days=days)
    with Session(get_engine()) as session:

        def count(query) -> int:
            return session.scalar(query) or 0

        rows = clocks(session, start)
        report = sla_report(session, None, end)
        uploads = select(UploadRow.upload_id).where(UploadRow.received_at >= start)
        earlier = IncidentRow.created_at.between(start - timedelta(days=days), start)
        status = {r.incident_id: r.status for r in rows}
        notable = session.scalars(
            select(IncidentRow)
            .where(IncidentRow.created_at >= start, IncidentRow.risk_score.is_not(None))
            .order_by(*RISK_ORDER, IncidentRow.incident_id)
            .limit(5)
        ).all()
        return Digest(
            start=start,
            end=end,
            events=count(
                select(func.count()).select_from(EventRow).where(EventRow.upload_id.in_(uploads))
            ),
            alerts=count(
                select(func.count()).select_from(AlertRow).where(AlertRow.created_at >= start)
            ),
            incidents=len(rows),
            incidents_before=count(select(func.count()).select_from(IncidentRow).where(earlier)),
            by_level=dict(Counter(r.level or "not_scored" for r in rows)),
            verdicts={v: sum(1 for r in rows if r.verdict == v.value) for v in Verdict},
            open=sum(1 for r in clocks(session) if r.open),
            overdue=sum(level.overdue for level in report.levels),
            median_decide_seconds=_median([_seconds(r.created_at, r.decided_at) for r in rows]),
            simulated_actions=count(
                select(func.count())
                .select_from(AuditRow)
                .where(
                    AuditRow.event_type == AuditEventType.ACTION_SIMULATED.value,
                    AuditRow.occurred_at >= start,
                )
            ),
            top_types=[
                NamedCount(name=name, count=n)
                for name, n in Counter(r.incident_type or "Unknown" for r in rows).most_common(5)
            ],
            notable=[
                DigestIncident(
                    incident_id=row.incident_id,
                    incident_type=row.incident_type,
                    level=row.risk_level,
                    status=status.get(row.incident_id, IncidentStatus.NEW),
                    score=row.risk_score,
                )
                for row in notable
            ],
        )
