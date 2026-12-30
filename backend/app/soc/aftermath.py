"""After an incident: how long it took, what to learn from it, and the record for a GRC tool.

The times to detect, contain and recover are worked out from the incident's own stored moments
(M07-04, M12-04). They are never typed in and never stored apart from an approved review. The
review is drafted by rules from the same records; people write the cause and the lessons, and a
second person approves it.
"""

from collections import defaultdict
from collections.abc import Sequence
from datetime import date, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter
from pydantic import Field
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.analysis.store import latest_report
from app.api.alerts import alerts_of_incident
from app.assets.store import get_assets
from app.auth.access import CurrentIdentity
from app.cases.models import IncidentCaseRow
from app.contracts import AuditEventType, Incident, RiskLevel, Severity
from app.contracts.common import Id, NonEmptyStr, UtcDatetime, _Contract
from app.correlation.nist import text_of
from app.db import get_engine
from app.incidents.models import IncidentRow
from app.incidents.projection import RiskAfterResponse, risk_after_response, target_asset_id
from app.jobs.queue import utcnow
from app.response.models import AuditRow, IncidentLifecycleRow, StatusHistoryRow
from app.soc.breach import BreachState, breach_state
from app.soc.common import (
    FINISHED,
    Count,
    Hours,
    Line,
    Short,
    Written,
    change,
    conflict,
    missing,
    require_incident,
    since,
)
from app.soc.metrics import SlaTargetState, targets
from app.soc.models import (
    CaseDeadlineRow,
    CaseTaskRow,
    IncidentReviewRow,
    PlaybookRunRow,
    VulnerabilityRow,
)

router = APIRouter()

Seconds = Annotated[float, Field(ge=0)]
ISOLATING = ("S1", "S2", "S3")
MAX_TIMELINE = 200


# ---- times to detect, contain and recover ------------------------------------------------------


class ResponseTimes(_Contract):
    """Seconds, from the stored moments of one incident. null: it has not happened."""

    first_event_at: UtcDatetime = Field(description="The first log line of the attack.")
    detected_at: UtcDatetime = Field(description="ICD created the incident.")
    contained_at: UtcDatetime | None = Field(description="First simulated isolation.")
    recovered_at: UtcDatetime | None = Field(description="Resolved or closed by a person.")
    mttd_sec: Seconds = Field(description="First event to detection. Large for an old log file.")
    mttc_sec: Seconds | None = Field(description="Detection to containment (simulated).")
    mttr_sec: Seconds | None = Field(description="Detection to the end of the case in ICD.")


def _finished_at(changes: Sequence[tuple[str, datetime]], status: str) -> datetime | None:
    """When the case ended, if it is ended now. A reopened incident counts to its last end."""
    if status not in FINISHED:
        return None
    ended = None
    for new, at in changes:
        ended = (ended or at) if new in FINISHED else None
    return ended


def response_times(session: Session, rows: Sequence[IncidentRow]) -> dict[str, ResponseTimes]:
    ids = [r.incident_id for r in rows]
    changes: dict[str, list[tuple[str, datetime]]] = defaultdict(list)
    for incident_id, new, at in session.execute(
        select(
            StatusHistoryRow.incident_id, StatusHistoryRow.new_status, StatusHistoryRow.changed_at
        )
        .where(StatusHistoryRow.incident_id.in_(ids))
        .order_by(StatusHistoryRow.seq)
    ):
        changes[incident_id].append((new, at))
    status = dict(
        session.execute(
            select(IncidentLifecycleRow.incident_id, IncidentLifecycleRow.status).where(
                IncidentLifecycleRow.incident_id.in_(ids)
            )
        ).all()
    )
    details = AuditRow.details
    contained = dict(
        session.execute(
            select(AuditRow.incident_id, func.min(AuditRow.occurred_at))
            .where(
                AuditRow.incident_id.in_(ids),
                AuditRow.event_type == AuditEventType.ACTION_SIMULATED.value,
                AuditRow.result == "success",
                or_(
                    details["action"].astext == "isolate",
                    and_(
                        details["scenario_id"].astext.in_(ISOLATING),
                        details["failure_reason"].astext.is_(None),
                    ),
                ),
            )
            .group_by(AuditRow.incident_id)
        ).all()
    )

    def seconds(start: datetime, end: datetime | None) -> float | None:
        return None if end is None else max(0.0, (end - start).total_seconds())

    found = {}
    for row in rows:
        held = contained.get(row.incident_id)
        ended = _finished_at(changes[row.incident_id], status.get(row.incident_id, "new"))
        found[row.incident_id] = ResponseTimes(
            first_event_at=row.first_event_at,
            detected_at=row.created_at,
            contained_at=held,
            recovered_at=ended,
            mttd_sec=seconds(row.first_event_at, row.created_at),
            mttc_sec=seconds(row.created_at, held),
            mttr_sec=seconds(row.created_at, ended),
        )
    return found


class MeanTime(_Contract):
    mean_sec: Seconds | None = Field(description="null: it happened in no incident.")
    incidents: Count = Field(description="Incidents behind the mean.")
    in_time: Count
    target_minutes: int


class LevelTimes(_Contract):
    level: RiskLevel
    incidents: Count
    detect: MeanTime
    contain: MeanTime
    recover: MeanTime


class ResponseTimeReport(_Contract):
    """The means that MTTD, MTTC and MTTR stand for, by risk level."""

    levels: list[LevelTimes]


STEPS = (
    ("detect", "mttd_sec", "detect_minutes"),
    ("contain", "mttc_sec", "contain_minutes"),
    ("recover", "mttr_sec", "recover_minutes"),
)


@router.get("/metrics/response-times", response_model=ResponseTimeReport)
def response_time_report(hours: Hours = None) -> ResponseTimeReport:
    first = since(hours)
    with Session(get_engine()) as session:
        query = select(IncidentRow).where(IncidentRow.risk_level.is_not(None))
        if first is not None:
            query = query.where(IncidentRow.created_at >= first)
        rows = session.scalars(query).all()
        times = response_times(session, rows)
        levels = []
        for level, target in targets(session).items():
            mine = [times[r.incident_id] for r in rows if r.risk_level == level]
            means = {}
            for step, name, limit in STEPS:
                known = [v for t in mine if (v := getattr(t, name)) is not None]
                minutes = getattr(target, limit)
                means[step] = MeanTime(
                    mean_sec=sum(known) / len(known) if known else None,
                    incidents=len(known),
                    in_time=sum(v <= minutes * 60 for v in known),
                    target_minutes=minutes,
                )
            levels.append(LevelTimes(level=level, incidents=len(mine), **means))
        return ResponseTimeReport(levels=levels)


# ---- the after-action review -------------------------------------------------------------------


class TimelineEntry(_Contract):
    at: UtcDatetime
    text: NonEmptyStr
    who: str | None = Field(description="null: the system, or the attacker.")


class TimeCheck(_Contract):
    step: Literal["detect", "contain", "recover"]
    seconds: Seconds | None
    target_minutes: int | None = Field(description="null: the incident has no risk level.")
    met: bool | None = Field(description="null: it has not happened, or there is no target.")


class Finding(_Contract):
    """Found by a rule in the records of the incident."""

    kind: Literal["good", "improve"]
    text: NonEmptyStr
    proposal: str | None = Field(description="A change to propose, such as to a playbook.")


class ReviewAction(_Contract):
    text: Line
    owner: Short
    due: date


class WrittenReview(_Contract):
    root_cause: NonEmptyStr
    lessons: NonEmptyStr
    actions: list[ReviewAction]
    exercise_run_id: str | None
    version: int
    written_by: NonEmptyStr
    written_at: UtcDatetime
    approved_by: str | None
    approved_at: UtcDatetime | None


class IncidentReview(_Contract):
    incident_id: Id
    finished: bool = Field(description="An approval waits until the case has ended.")
    what: NonEmptyStr
    times: ResponseTimes
    checks: list[TimeCheck]
    recovery_limit: str | None = Field(
        description="The recovery time that the business profile of the target allows."
    )
    timeline: list[TimelineEntry]
    findings: list[Finding]
    written: WrittenReview | None
    changed_since_approval: bool = Field(
        description="The facts of the incident are not the ones that were approved."
    )


class ReviewInput(_Contract):
    root_cause: Written = Field(description="Why the attack could happen.")
    lessons: Written
    actions: list[ReviewAction] = Field(default_factory=list, max_length=30)
    exercise_run_id: Annotated[str, Field(min_length=1, max_length=128)] | None = Field(
        default=None, description="The number of the exercise, when this was a test."
    )
    version: int = Field(default=0, ge=0, description="The version that was read; 0 = none.")


class ReviewApproval(_Contract):
    version: int = Field(ge=1, description="The version that was read.")


# Audit records that tell the story of a case, in words. The rest stays in the audit trail.
STORY = {
    AuditEventType.INCIDENT_CREATED: "ICD created the incident",
    AuditEventType.ANALYSIS_FAILED: "The AI analysis failed",
    AuditEventType.RESPONSE_WINDOW_OPENED: "The response window opened",
    AuditEventType.RESPONSE_WINDOW_EXPIRED: "The response window ended without a decision",
    AuditEventType.RESPONSE_SAFETY_ESCALATED: "The safety rules left the decision to a person",
    AuditEventType.CASE_ASSIGNED: "The case got an owner",
    AuditEventType.DECISION_RECORDED: "A decision was recorded",
    AuditEventType.CASE_VERDICT_RECORDED: "The verdict was recorded",
    AuditEventType.PLAYBOOK_STARTED: "A playbook was started",
    AuditEventType.BREACH_CONFIRMED: "The breach of personal data was confirmed",
    AuditEventType.BREACH_WITHDRAWN: "The breach was withdrawn",
    AuditEventType.CASE_DEADLINE_CHANGED: "A deadline was started or met",
}


def _timeline(session: Session, row: IncidentRow, times: ResponseTimes) -> list[TimelineEntry]:
    entries = [
        TimelineEntry(at=row.first_event_at, text="The first event of the attack", who=None),
        TimelineEntry(at=row.last_event_at, text="The last event of the attack", who=None),
    ]
    if times.contained_at:
        text = "The host was isolated (simulated)"
        entries.append(TimelineEntry(at=times.contained_at, text=text, who=None))
    for record in session.scalars(
        select(AuditRow)
        .where(
            AuditRow.incident_id == row.incident_id,
            AuditRow.result == "success",
            AuditRow.event_type.in_([e.value for e in STORY]),
        )
        .order_by(AuditRow.seq)
    ):
        entries.append(
            TimelineEntry(
                at=record.occurred_at,
                text=STORY[AuditEventType(record.event_type)],
                who=None if record.actor == "system" else record.actor,
            )
        )
    for new, at, actor in session.execute(
        select(StatusHistoryRow.new_status, StatusHistoryRow.changed_at, StatusHistoryRow.actor)
        .where(
            StatusHistoryRow.incident_id == row.incident_id,
            StatusHistoryRow.new_status.in_(FINISHED),
        )
        .order_by(StatusHistoryRow.seq)
    ):
        who = None if actor == "system" else actor
        entries.append(TimelineEntry(at=at, text=f"The case was {new}", who=who))
    return sorted(entries, key=lambda e: e.at)[:MAX_TIMELINE]


def _checks(times: ResponseTimes, target: SlaTargetState | None) -> list[TimeCheck]:
    checks = []
    for step, name, limit in STEPS:
        took = getattr(times, name)
        minutes = getattr(target, limit) if target else None
        met = None if took is None or minutes is None else took <= minutes * 60
        checks.append(TimeCheck(step=step, seconds=took, target_minutes=minutes, met=met))
    return checks


WORDS = {
    "detect": (
        "detected",
        "Send the logs more often, or add a rule that sees this attack earlier.",
    ),
    "contain": ("contained", "Name who decides at night, and practise the response."),
    "recover": ("closed", "Practise the recovery, and write the steps into the playbook."),
}


def _findings(
    session: Session, incident: Incident, checks: list[TimeCheck], finished: bool, now: datetime
) -> list[Finding]:
    found: list[Finding] = []

    def add(good: bool, text: str, proposal: str | None = None) -> None:
        kind = "good" if good else "improve"
        found.append(Finding(kind=kind, text=text, proposal=None if good else proposal))

    incident_id = incident.incident_id
    for check in checks:
        word, proposal = WORDS[check.step]
        if check.met is not None:
            add(check.met, f"The attack was {word} {'inside' if check.met else 'after'} the target "
                f"of {check.target_minutes} minutes.", proposal)  # fmt: skip
        elif check.step == "contain" and finished:
            add(False, "The case ended without isolating the target.",
                "Say in the playbook when a target need not be isolated.")  # fmt: skip
    rated = incident.risk.nist.assets if incident.risk and incident.risk.nist else []
    for asset in rated:
        name = asset.asset_id or asset.asset or "A target"
        if asset.asset_id is None:
            add(False, f"{name} is not in the asset register, so its impact was assumed.",
                f"Register {name} with an owner and a business profile.")  # fmt: skip
        elif asset.impact_basis != "confirmed":
            add(False, f"The impact of {name} was not confirmed.",
                f"Ask the Risk Owner to confirm the impact of {name}.")  # fmt: skip
        if asset.success_seen or asset.outcome == "confirmed":
            add(False, f"The attack worked on {name}.",
                f"Find why it worked on {name}, repair it and test it again.")  # fmt: skip
        elif asset.outcome == "blocked":
            add(True, f"The attack on {name} was blocked.")
    ids = [a.asset_id for a in rated if a.asset_id]
    used = {(a.asset_id, w) for a in rated for w in a.weaknesses}
    for weakness in session.scalars(
        select(VulnerabilityRow)
        .where(VulnerabilityRow.asset_id.in_(ids), VulnerabilityRow.status != "fixed")
        .order_by(VulnerabilityRow.vulnerability_id)
    ):
        if (weakness.asset_id, weakness.cve) in used:
            add(False, f"The attack used {weakness.cve} on {weakness.asset_id}, still not "
                "repaired.", f"Repair {weakness.cve} on {weakness.asset_id}.")  # fmt: skip
    if session.scalar(
        select(PlaybookRunRow.run_id).where(PlaybookRunRow.incident_id == incident_id).limit(1)
    ):
        add(True, "A playbook was used.")
    else:
        kind = incident.incident_type or "this kind of attack"
        add(False, "No playbook was used.", f"Write or choose a playbook for {kind}.")
    left = session.scalar(
        select(func.count())
        .select_from(CaseTaskRow)
        .where(CaseTaskRow.incident_id == incident_id, CaseTaskRow.state == "open")
    )
    if left and finished:
        add(False, f"Tasks still open at the end: {left}.", "Finish them, or skip with a reason.")
    for clock in session.scalars(
        select(CaseDeadlineRow)
        .where(CaseDeadlineRow.incident_id == incident_id)
        .order_by(CaseDeadlineRow.due_at)
    ):
        if clock.met_at is not None:
            good = clock.met_at <= clock.due_at
            add(good, f"{clock.name}: done {'in time' if good else 'late'}.",
                "Prepare the text and the contacts of this report beforehand.")  # fmt: skip
        elif clock.due_at < now:
            add(False, f"{clock.name}: overdue.", "Report at once, and explain the delay.")
    case = session.get(IncidentCaseRow, incident_id)
    if finished and (case is None or case.verdict is None):
        add(False, "The case has no verdict.", "Record a verdict before a case is closed.")
    if incident.analysis_status.value == "failed":
        add(False, "The AI analysis failed, so people worked without it.",
            "Check the model on the page SOC Operations.")  # fmt: skip
    return found


def _written(row: IncidentReviewRow | None) -> WrittenReview | None:
    if row is None:
        return None
    return WrittenReview(**{name: getattr(row, name) for name in WrittenReview.model_fields})


def _facts(session: Session, incident_id: str, now: datetime) -> dict[str, Any]:
    require_incident(session, incident_id)
    row = session.get_one(IncidentRow, incident_id)
    incident = Incident.model_validate(row.data)
    lifecycle = session.get(IncidentLifecycleRow, incident_id)
    finished = lifecycle is not None and lifecycle.status in FINISHED
    times = response_times(session, [row])[incident_id]
    checks = _checks(times, targets(session).get(row.risk_level or ""))
    hosts = [a.asset for a in incident.risk.nist.assets if a.asset] if (
        incident.risk and incident.risk.nist) else []  # fmt: skip
    risk = f"risk {text_of(incident.risk.nist.assets[0].risk)}" if hosts else "no risk rating"
    limit = None
    if asset_id := target_asset_id(lifecycle):
        [asset] = get_assets(session, [asset_id])
        if asset.recovery_time_minutes is not None:
            limit = f"{asset_id} must work again within {asset.recovery_time_minutes} minutes."
    return {
        "finished": finished,
        "what": f"{incident.incident_type or 'Activity that is not classified'} on "
        f"{', '.join(hosts) or 'a target that the logs do not name'}, {risk}.",
        "times": times,
        "checks": checks,
        "recovery_limit": limit,
        "timeline": _timeline(session, row, times),
        "findings": _findings(session, incident, checks, finished, now),
    }


def _copy(facts: dict[str, Any]) -> dict[str, Any]:
    """What an approval keeps: the facts as the person saw them."""
    return {
        "times": facts["times"].model_dump(mode="json"),
        "checks": [c.model_dump(mode="json") for c in facts["checks"]],
        "findings": [f.model_dump(mode="json") for f in facts["findings"]],
    }


def review_of(session: Session, incident_id: str, now: datetime) -> IncidentReview:
    facts = _facts(session, incident_id, now)
    row = session.get(IncidentReviewRow, incident_id)
    kept = row.approved_copy if row else None
    return IncidentReview(
        incident_id=incident_id,
        **facts,
        written=_written(row),
        changed_since_approval=kept is not None and kept != _copy(facts),
    )


@router.get("/incidents/{incident_id}/review", response_model=IncidentReview)
def get_review(incident_id: str) -> IncidentReview:
    with Session(get_engine()) as session:
        return review_of(session, incident_id, utcnow())


@router.put("/incidents/{incident_id}/review", response_model=IncidentReview)
def write_review(incident_id: str, body: ReviewInput, who: CurrentIdentity) -> IncidentReview:
    """A changed review needs a new approval."""

    def work(session: Session, now: datetime):
        require_incident(session, incident_id)
        row = session.get(IncidentReviewRow, incident_id)
        if (row.version if row else 0) != body.version:
            raise conflict("Somebody else changed this review. Read it again first.")
        row = row or IncidentReviewRow(incident_id=incident_id)
        row.approved_by = row.approved_at = row.approved_copy = None
        row.root_cause, row.lessons = body.root_cause, body.lessons
        row.actions = [a.model_dump(mode="json") for a in body.actions]
        row.exercise_run_id = body.exercise_run_id
        row.version, row.written_by, row.written_at = body.version + 1, who.user, now
        session.add(row)
        return None, {
            "version": row.version, "actions": len(body.actions),
            "exercise_run_id": body.exercise_run_id,
        }  # fmt: skip

    change(who, AuditEventType.REVIEW_WRITTEN, work, incident_id)
    return get_review(incident_id)


@router.post("/incidents/{incident_id}/review/approval", response_model=IncidentReview)
def approve_review(incident_id: str, body: ReviewApproval, who: CurrentIdentity) -> IncidentReview:
    def work(session: Session, now: datetime):
        facts = _facts(session, incident_id, now)
        row = session.get(IncidentReviewRow, incident_id)
        if row is None:
            raise missing("review of incident", incident_id)
        if row.version != body.version:
            raise conflict("The review was changed. Read it again before you approve it.")
        if row.approved_by is not None:
            raise conflict(f"{row.approved_by} approved this version already.")
        if row.written_by == who.user:
            raise conflict("You wrote this review, so another person must approve it.")
        if not facts["finished"]:
            raise conflict("The incident is still open. A review is approved after its end.")
        row.approved_by, row.approved_at, row.approved_copy = who.user, now, _copy(facts)
        return None, {"version": row.version, "written_by": row.written_by}

    change(who, AuditEventType.REVIEW_APPROVED, work, incident_id)
    return get_review(incident_id)


# ---- the record for a GRC tool -----------------------------------------------------------------


class GrcAlert(_Contract):
    alert_id: Id
    title: NonEmptyStr
    severity: Severity | None
    mitre_technique_id: str | None
    first_event_at: UtcDatetime


class GrcRecord(_Contract):
    """One incident in the words of a GRC tool (M01-05). ICD offers it and sends it nowhere."""

    format: Literal["icd-grc-incident-1"] = "icd-grc-incident-1"
    generated_at: UtcDatetime
    incident_id: Id
    exercise_run_id: str | None
    incident_type: str | None
    status: NonEmptyStr
    target_asset: str | None = Field(description="ID in the asset register.")
    target_host: str | None
    mitre_technique_id: str | None = Field(description="Of the first alert that names one.")
    mitre_technique_ids: list[NonEmptyStr]
    alerts: list[GrcAlert]
    risk_level: str | None = Field(description="Of the five levels of NIST SP 800-30.")
    risk_reasons: list[NonEmptyStr] = Field(description="Of the asset that decides the risk.")
    explanation: str | None = Field(description="Summary by the AI; a draft, never a decision.")
    explanation_by: str | None = Field(description="The model.")
    mttd_sec: Seconds
    mttc_sec: Seconds | None
    mttr_sec: Seconds | None
    containment_action: str | None = Field(description="S1 to S3; null = no isolation chosen.")
    containment_status: Literal["not_contained", "contained_simulated"]
    residual_status: NonEmptyStr = Field(description="The level after the response, or none.")
    residual: RiskAfterResponse = Field(description="Always projected: actions are simulated.")
    breach: BreachState
    review_approved: bool


def grc_record(session: Session, incident_id: str, now: datetime) -> GrcRecord:
    require_incident(session, incident_id)
    row = session.get_one(IncidentRow, incident_id)
    incident = Incident.model_validate(row.data)
    lifecycle = session.get(IncidentLifecycleRow, incident_id)
    times = response_times(session, [row])[incident_id]
    residual = risk_after_response(session, [incident])[incident_id]
    review = session.get(IncidentReviewRow, incident_id)
    report = latest_report(get_engine(), incident_id)
    alerts = alerts_of_incident(session, incident_id)
    techniques = list(dict.fromkeys(a.technique_id for a in alerts if a.technique_id))
    decider = incident.risk.nist.assets[0] if incident.risk and incident.risk.nist else None
    after = residual.projected
    return GrcRecord(
        generated_at=now,
        incident_id=incident_id,
        exercise_run_id=review.exercise_run_id if review else None,
        incident_type=incident.incident_type,
        status=lifecycle.status if lifecycle else "new",
        target_asset=target_asset_id(lifecycle),
        target_host=lifecycle.target_host if lifecycle else None,
        mitre_technique_id=techniques[0] if techniques else None,
        mitre_technique_ids=techniques,
        alerts=[
            GrcAlert(
                alert_id=a.alert_id,
                title=a.title,
                severity=a.severity,
                mitre_technique_id=a.technique_id,
                first_event_at=a.first_event_at,
            )
            for a in alerts
        ],
        risk_level=decider.risk.value if decider else row.risk_level,
        risk_reasons=decider.reasons if decider else [],
        # Masked, as the model wrote it: this record leaves ICD, and names stay inside.
        explanation=report.summary if report else None,
        explanation_by=report.model_id if report else None,
        mttd_sec=times.mttd_sec,
        mttc_sec=times.mttc_sec,
        mttr_sec=times.mttr_sec,
        containment_action=residual.scenario_id.value if residual.scenario_id else None,
        containment_status="contained_simulated"
        if lifecycle and lifecycle.isolated
        else "not_contained",
        residual_status=f"projected: {text_of(after.after)}" if after else "not reduced",
        residual=residual,
        breach=breach_state(session, incident_id),
        review_approved=review is not None and review.approved_by is not None,
    )


@router.get("/incidents/{incident_id}/grc-record", response_model=GrcRecord)
def get_grc_record(incident_id: str) -> GrcRecord:
    with Session(get_engine()) as session:
        return grc_record(session, incident_id, utcnow())
