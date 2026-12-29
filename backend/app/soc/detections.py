"""Operating the detection rules: switch, expected activity, coverage, and a run over the past.

A rule itself is only changed in its reviewed file (app/detection/rules.toml). What people can do
here is switch one off with a reason, mark activity as explained, and try other limits without
storing anything. All of it is recorded, and none of it changes an alert that exists.
"""

from collections import defaultdict
from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter
from pydantic import Field
from sqlalchemy import ColumnElement, and_, false, func, or_, select
from sqlalchemy.orm import Session

from app.api.schemas import DatasetSource
from app.auth.access import CurrentIdentity
from app.cases.models import IncidentCaseRow
from app.contracts import AuditEventType, Event
from app.contracts.common import Id, NonEmptyStr, UtcDatetime, _Contract
from app.correlation.tactics import load_tactics_config
from app.db import get_engine
from app.detection.engine import Detector
from app.detection.models import AlertRow
from app.detection.rules import RuleSet, active_rules
from app.jobs.queue import unfinished_uploads, utcnow
from app.models import EventRow
from app.soc.common import Count, Hours, Written, change, conflict, invalid, missing, since
from app.soc.models import ExpectedActivityRow, RuleStateRow

router = APIRouter()

MAX_TRIED_EVENTS = 200_000
MAX_EXPECTED_DAYS = 180
EntityField = Literal["host", "src_ip", "user"]


# ---- rule switch -----------------------------------------------------------------------------


class RuleState(_Contract):
    rule_id: Id
    enabled: bool
    reason: str | None = Field(description="Why it was last switched; null: never.")
    changed_by: str | None
    changed_at: UtcDatetime | None


class RuleStates(_Contract):
    items: list[RuleState]


class RuleSwitch(_Contract):
    enabled: bool
    reason: Written


def disabled_rules(session: Session) -> frozenset[str]:
    return frozenset(session.scalars(select(RuleStateRow.rule_id).where(~RuleStateRow.enabled)))


def enabled_rules(session: Session) -> RuleSet:
    """The reviewed rule set without the switched-off rules. Its hash stays that of the file."""
    rules = active_rules()
    off = disabled_rules(session)
    if not off:
        return rules
    return rules.model_copy(update={"rules": [r for r in rules.rules if r.id not in off]})


def _states() -> RuleStates:
    with Session(get_engine()) as session:
        rows = {row.rule_id: row for row in session.scalars(select(RuleStateRow))}
    return RuleStates(
        items=[
            RuleState(
                rule_id=rule.id,
                enabled=row.enabled if row else True,
                reason=row.reason if row else None,
                changed_by=row.changed_by if row else None,
                changed_at=row.changed_at if row else None,
            )
            for rule in active_rules().rules
            for row in [rows.get(rule.id)]
        ]
    )


@router.get("/detection/rule-states", response_model=RuleStates)
def rule_states() -> RuleStates:
    return _states()


@router.put("/detection/rules/{rule_id}/state", response_model=RuleStates)
def switch_rule(rule_id: str, body: RuleSwitch, who: CurrentIdentity) -> RuleStates:
    """For the uploads that are read from now on. Alerts that exist stay as they are."""
    if rule_id not in {r.id for r in active_rules().rules}:
        raise missing("rule", rule_id)

    def work(session: Session, now):
        row = session.get(RuleStateRow, rule_id, with_for_update=True)
        if (row.enabled if row else True) == body.enabled:
            return None, None
        if row is None:
            row = RuleStateRow(rule_id=rule_id)
            session.add(row)
        row.enabled, row.reason = body.enabled, body.reason
        row.changed_by, row.changed_at = who.user, now
        return None, {"rule_id": rule_id, "enabled": body.enabled, "reason": body.reason}

    change(who, AuditEventType.DETECTION_RULE_SWITCHED, work)
    return _states()


# ---- expected activity -----------------------------------------------------------------------


class ExpectedActivity(_Contract):
    entry_id: int
    rule_id: str | None = Field(description="Null: alerts of any rule.")
    field: EntityField
    value: NonEmptyStr
    reason: NonEmptyStr
    created_by: NonEmptyStr
    created_at: UtcDatetime
    expires_at: UtcDatetime
    ended_at: UtcDatetime | None
    ended_by: str | None
    active: bool
    alert_count: Count = Field(description="Alerts that it marks, or marked, in its time.")


class ExpectedActivityList(_Contract):
    items: list[ExpectedActivity]


class ExpectedActivityInput(_Contract):
    rule_id: Id | None = None
    field: EntityField
    value: Annotated[str, Field(min_length=1, max_length=255)]
    reason: Written
    days: int = Field(ge=1, le=MAX_EXPECTED_DAYS, description="How long the explanation holds.")


def _marks(entry: ExpectedActivityRow) -> ColumnElement[bool]:
    rule = [AlertRow.rule_id == entry.rule_id] if entry.rule_id else []
    return and_(
        AlertRow.entities[entry.field].astext == entry.value,
        AlertRow.created_at <= (entry.ended_at or entry.expires_at),
        *rule,
    )


def active_entries(session: Session) -> list[ExpectedActivityRow]:
    now = utcnow()
    return list(
        session.scalars(
            select(ExpectedActivityRow)
            .where(ExpectedActivityRow.ended_at.is_(None), ExpectedActivityRow.expires_at > now)
            .order_by(ExpectedActivityRow.entry_id)
        )
    )


def expected_condition(entries: list[ExpectedActivityRow]) -> ColumnElement[bool]:
    """Alerts that a person has explained. NULL entities do not count as a match."""
    return func.coalesce(or_(false(), *(_marks(e) for e in entries)), False)


def explained_by(alert: AlertRow, entries: list[ExpectedActivityRow]) -> int | None:
    for entry in entries:
        if (entry.rule_id in (None, alert.rule_id)) and (
            alert.entities.get(entry.field) == entry.value and alert.created_at <= entry.expires_at
        ):
            return entry.entry_id
    return None


def _entries() -> ExpectedActivityList:
    now = utcnow()
    with Session(get_engine()) as session:
        rows = list(
            session.scalars(
                select(ExpectedActivityRow).order_by(ExpectedActivityRow.entry_id.desc()).limit(500)
            )
        )
        counts = {
            row.entry_id: session.scalar(
                select(func.count()).select_from(AlertRow).where(_marks(row))
            )
            for row in rows
        }
    names = set(ExpectedActivity.model_fields) - {"active", "alert_count"}
    return ExpectedActivityList(
        items=[
            ExpectedActivity(
                **{name: getattr(row, name) for name in names},
                active=row.ended_at is None and row.expires_at > now,
                alert_count=counts[row.entry_id] or 0,
            )
            for row in rows
        ]
    )


@router.get("/expected-activity", response_model=ExpectedActivityList)
def list_expected() -> ExpectedActivityList:
    return _entries()


@router.post("/expected-activity", status_code=201, response_model=ExpectedActivityList)
def add_expected(body: ExpectedActivityInput, who: CurrentIdentity) -> ExpectedActivityList:
    """Marks matching alerts as explained. They stay visible; incidents keep their risk."""
    value = body.value.strip()
    if not value:
        raise invalid("Give the host, address or account.")
    if body.rule_id is not None and body.rule_id not in {r.id for r in active_rules().rules}:
        raise invalid(f"No rule with ID {body.rule_id} exists.")

    def work(session: Session, now):
        same = [
            e
            for e in active_entries(session)
            if (e.rule_id, e.field, e.value) == (body.rule_id, body.field, value)
        ]
        if same:
            raise conflict("This activity is already marked as expected.")
        row = ExpectedActivityRow(
            rule_id=body.rule_id,
            field=body.field,
            value=value,
            reason=body.reason,
            created_by=who.user,
            created_at=now,
            expires_at=now + timedelta(days=body.days),
        )
        session.add(row)
        session.flush()
        return None, {
            "entry_id": row.entry_id,
            "rule_id": body.rule_id,
            "field": body.field,
            "value": value,
            "days": body.days,
            "reason": body.reason,
        }

    change(who, AuditEventType.EXPECTED_ACTIVITY_ADDED, work)
    return _entries()


@router.post("/expected-activity/{entry_id}/end", response_model=ExpectedActivityList)
def end_expected(entry_id: int, who: CurrentIdentity) -> ExpectedActivityList:
    def work(session: Session, now):
        row = session.get(ExpectedActivityRow, entry_id, with_for_update=True)
        if row is None:
            raise missing("expected activity", entry_id)
        if row.ended_at is not None or row.expires_at <= now:
            raise conflict("This entry has already ended.")
        row.ended_at, row.ended_by = now, who.user
        return None, {"entry_id": entry_id, "field": row.field, "value": row.value}

    change(who, AuditEventType.EXPECTED_ACTIVITY_ENDED, work)
    return _entries()


# ---- tuning and coverage ---------------------------------------------------------------------


class RuleQuality(_Contract):
    """What people decided about the incidents behind a rule's alerts. Few verdicts prove little,
    so the counts are always shown with the share."""

    rule_id: Id
    title: NonEmptyStr
    source: Literal["icd_rule", "source_tool"]
    alerts: Count
    incidents: Count
    true_positive: Count
    benign_true_positive: Count
    false_positive: Count
    undecided: Count
    explained: Count = Field(description="Alerts marked as expected activity.")
    enabled: bool


class RuleQualityList(_Contract):
    items: list[RuleQuality]


@router.get("/detection/quality", response_model=RuleQualityList)
def rule_quality(hours: Hours = None) -> RuleQualityList:
    first = since(hours)
    window = [] if first is None else [AlertRow.last_event_at >= first]
    with Session(get_engine()) as session:
        off = disabled_rules(session)
        entries = active_entries(session)
        alerts = session.execute(
            select(
                AlertRow.rule_id,
                AlertRow.source,
                func.max(AlertRow.title),
                func.count(),
                func.count(func.distinct(AlertRow.incident_id)),
                func.count().filter(expected_condition(entries)),
            )
            .where(*window)
            .group_by(AlertRow.rule_id, AlertRow.source)
        ).all()
        pairs = (
            select(AlertRow.rule_id, AlertRow.source, AlertRow.incident_id)
            .where(AlertRow.incident_id.is_not(None), *window)
            .distinct()
            .subquery()
        )
        verdicts: dict[tuple[str, str], dict[str, int]] = defaultdict(dict)
        for rule_id, source, verdict, count in session.execute(
            select(pairs.c.rule_id, pairs.c.source, IncidentCaseRow.verdict, func.count())
            .join(IncidentCaseRow, IncidentCaseRow.incident_id == pairs.c.incident_id)
            .where(IncidentCaseRow.verdict.is_not(None))
            .group_by(pairs.c.rule_id, pairs.c.source, IncidentCaseRow.verdict)
        ):
            verdicts[(rule_id, source)][verdict] = count
    items = []
    for rule_id, source, title, count, incidents, explained in alerts:
        decided = verdicts.get((rule_id, source), {})
        items.append(
            RuleQuality(
                rule_id=rule_id,
                title=title,
                source=source,
                alerts=count,
                incidents=incidents,
                true_positive=decided.get("true_positive", 0),
                benign_true_positive=decided.get("benign_true_positive", 0),
                false_positive=decided.get("false_positive", 0),
                undecided=incidents - sum(decided.values()),
                explained=explained,
                enabled=source != "icd_rule" or rule_id not in off,
            )
        )
    return RuleQualityList(items=sorted(items, key=lambda i: (-i.alerts, i.rule_id)))


class TechniqueCoverage(_Contract):
    technique_id: NonEmptyStr
    name: NonEmptyStr
    rules: list[NonEmptyStr] = Field(description="Titles of the ICD rules that look for it.")
    rules_enabled: Count
    alerts: Count
    last_alert_at: UtcDatetime | None


class TacticCoverage(_Contract):
    tactic_id: NonEmptyStr
    name: NonEmptyStr
    techniques: list[TechniqueCoverage]


class Coverage(_Contract):
    """What ICD's own rules look for and what was found. ATT&CK has several hundred techniques;
    a technique that is not listed here has no ICD rule and no alert."""

    tactics: list[TacticCoverage]
    rules: Count
    techniques_with_rule: Count
    techniques_with_alert: Count
    unmapped_alerts: Count = Field(description="Alerts without a technique.")


@router.get("/detection/coverage", response_model=Coverage)
def coverage(hours: Hours = None) -> Coverage:
    rules = active_rules()
    tactics = load_tactics_config()
    first = since(hours)
    window = [] if first is None else [AlertRow.last_event_at >= first]
    with Session(get_engine()) as session:
        off = disabled_rules(session)
        raised = {
            row[0]: row[1:]
            for row in session.execute(
                select(
                    AlertRow.technique_id,
                    func.max(AlertRow.attack_type),
                    func.count(),
                    func.max(AlertRow.last_event_at),
                )
                .where(*window)
                .group_by(AlertRow.technique_id)
            )
        }
    unmapped = raised.pop(None, (None, 0, None))[1]
    looked_for: dict[str, list] = defaultdict(list)
    for rule in rules.rules:
        looked_for[rule.technique].append(rule)
    by_tactic: dict[str, list[TechniqueCoverage]] = defaultdict(list)
    for technique in sorted({*looked_for, *raised}):
        name = rules.techniques.get(technique) or raised.get(technique, (None,))[0] or technique
        _, count, last = raised.get(technique, (None, 0, None))
        entry = TechniqueCoverage(
            technique_id=technique,
            name=name,
            rules=[r.title for r in looked_for[technique]],
            rules_enabled=sum(1 for r in looked_for[technique] if r.id not in off),
            alerts=count,
            last_alert_at=last,
        )
        for tactic_id, _ in tactics.tactics_for(name) or (("", ""),):
            by_tactic[tactic_id].append(entry)
    names = dict(tactics.tactics)
    order = [t for t in ("TA0043", "TA0042", "TA0001", "TA0002", "TA0003", "TA0004", "TA0005",
                         "TA0112", "TA0006", "TA0007", "TA0008", "TA0009", "TA0011", "TA0010",
                         "TA0040") if t in names]  # fmt: skip
    found = [
        TacticCoverage(tactic_id=t, name=names[t], techniques=by_tactic.get(t, []))
        for t in [*order, *sorted(set(names) - set(order))]
    ]
    if by_tactic.get(""):
        found.append(
            TacticCoverage(tactic_id="-", name="No tactic mapped", techniques=by_tactic[""])
        )
    return Coverage(
        tactics=found,
        rules=len(rules.rules),
        techniques_with_rule=len(looked_for),
        techniques_with_alert=len(raised),
        unmapped_alerts=unmapped,
    )


# ---- evaluate on history ---------------------------------------------------------------------


class RuleTrial(_Contract):
    rule_id: Id
    dataset_id: DatasetSource
    min_events: int | None = Field(default=None, ge=1, le=10_000)
    window_minutes: int | None = Field(default=None, ge=1, le=1440)
    hours: int | None = Field(default=None, ge=1, le=24 * 366)


class TrialFinding(_Contract):
    entities: dict[str, str]
    event_count: Count
    first_event_at: UtcDatetime
    last_event_at: UtcDatetime


class TrialResult(_Contract):
    """Nothing is stored: no alert, no incident, and the rule stays as it is."""

    rule_id: Id
    events_read: Count
    capped: bool = Field(description="Only the newest events were read.")
    as_shipped: Count = Field(description="Alerts with the rule's own limits, on the same events.")
    as_tried: Count
    findings: list[TrialFinding] = Field(description="The first 100 of the tried limits.")


@router.post("/detection/evaluate", response_model=TrialResult)
def evaluate_rule(body: RuleTrial) -> TrialResult:
    rules = active_rules()
    rule = next((r for r in rules.rules if r.id == body.rule_id), None)
    if rule is None:
        raise missing("rule", body.rule_id)
    if body.dataset_id.value not in rule.sources:
        raise invalid(f"This rule reads {', '.join(rule.sources)} only.")
    limits: dict = {}
    if body.window_minutes is not None:
        limits["window_minutes"] = body.window_minutes
    if body.min_events is not None:
        if rule.after is not None:
            if body.min_events < 2:
                raise invalid("This rule needs at least 2 events: the ones before, and the match.")
            earlier = body.min_events - 1  # the catalogue shows the match too
            limits["after"] = rule.after.model_copy(update={"min_events": earlier})
        else:
            limits["min_events"] = body.min_events
    tried = rule.model_copy(update=limits)
    source = body.dataset_id.value
    own = Detector(rules.model_copy(update={"rules": [rule]}), source)
    other = Detector(rules.model_copy(update={"rules": [tried]}), source)
    where = [EventRow.dataset_id == source, EventRow.upload_id.not_in(unfinished_uploads())]
    if (first := since(body.hours)) is not None:
        where.append(EventRow.timestamp >= first)
    read = 0
    capped = False
    with Session(get_engine()) as session:
        for data in session.scalars(
            select(EventRow.data)
            .where(*where)
            .order_by(EventRow.timestamp.desc())
            .limit(MAX_TRIED_EVENTS + 1)
            .execution_options(yield_per=2000)
        ):
            if read == MAX_TRIED_EVENTS:
                capped = True
                break
            read += 1
            event = Event.model_validate(data).model_copy(update={"detections": []})
            own.add(event)
            other.add(event)
    found = other.findings()
    return TrialResult(
        rule_id=rule.id,
        events_read=read,
        capped=capped,
        as_shipped=len(own.findings()),
        as_tried=len(found),
        findings=[
            TrialFinding(
                entities={k: str(v) for k, v in f.group},
                event_count=f.event_count,
                first_event_at=f.hits[0].timestamp,
                last_event_at=f.hits[-1].timestamp,
            )
            for f in found[:100]
        ],
    )
