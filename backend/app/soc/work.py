"""Work around an incident: tasks, reporting deadlines, playbooks, shift handover, saved views.

A playbook is a list of steps for people. A step of kind `decision` is done on the decision page,
through the same approval as always; a playbook never starts an action by itself.
"""

import re
from datetime import datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import Field, StringConstraints
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.auth.access import CurrentIdentity
from app.auth.permissions import Permission, allowed
from app.cases.models import IncidentCaseRow
from app.contracts import AuditEventType, IncidentStatus, RiskLevel
from app.contracts.common import Id, NonEmptyStr, UtcDatetime, _Contract
from app.db import get_engine
from app.incidents.models import IncidentRow
from app.response.models import AuditRow, IncidentLifecycleRow
from app.soc import breach
from app.soc.common import (
    FINISHED,
    Count,
    Line,
    Short,
    Written,
    change,
    conflict,
    invalid,
    missing,
    require_incident,
)
from app.soc.models import (
    CaseDeadlineRow,
    CaseTaskRow,
    PlaybookRow,
    PlaybookRunRow,
    SavedViewRow,
    ShiftHandoverRow,
)

router = APIRouter()

StepKind = Literal["manual", "decision"]


def fields(model: type[_Contract], row: object, *leave_out: str) -> dict:
    return {name: getattr(row, name) for name in set(model.model_fields) - set(leave_out)}


# ---- tasks and deadlines ---------------------------------------------------------------------


class CaseTask(_Contract):
    task_id: int
    run_id: int | None
    kind: StepKind
    title: NonEmptyStr
    state: Literal["open", "done", "skipped"]
    note: str | None
    created_by: NonEmptyStr
    created_at: UtcDatetime
    finished_by: str | None
    finished_at: UtcDatetime | None


class CaseDeadline(_Contract):
    deadline_id: int
    name: NonEmptyStr
    starts_at: UtcDatetime
    due_at: UtcDatetime
    created_by: NonEmptyStr
    met_at: UtcDatetime | None
    met_by: str | None
    duty: str | None = Field(description="Set when a confirmed breach started it.")


class PlaybookRun(_Contract):
    run_id: int
    playbook_id: Id
    playbook_version: int
    name: NonEmptyStr
    started_by: NonEmptyStr
    started_at: UtcDatetime


class CaseWork(_Contract):
    incident_id: Id
    tasks: list[CaseTask]
    runs: list[PlaybookRun]
    deadlines: list[CaseDeadline]


class TaskInput(_Contract):
    title: Line


class TaskChange(_Contract):
    state: Literal["open", "done", "skipped"]
    note: Annotated[str, Field(max_length=2000)] | None = None


class DeadlineInput(_Contract):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    starts_at: UtcDatetime = Field(description="When the clock started, for example awareness.")
    hours: int = Field(ge=1, le=24 * 366)


def _work(incident_id: str) -> CaseWork:
    with Session(get_engine()) as session:
        require_incident(session, incident_id)

        def rows(model, order):
            return session.scalars(
                select(model).where(model.incident_id == incident_id).order_by(order)
            ).all()

        return CaseWork(
            incident_id=incident_id,
            tasks=[CaseTask(**fields(CaseTask, r)) for r in rows(CaseTaskRow, CaseTaskRow.task_id)],
            runs=[
                PlaybookRun(**fields(PlaybookRun, r))
                for r in rows(PlaybookRunRow, PlaybookRunRow.run_id)
            ],
            deadlines=[
                CaseDeadline(**fields(CaseDeadline, r))
                for r in rows(CaseDeadlineRow, CaseDeadlineRow.due_at)
            ],
        )


def _open_incident(session: Session, incident_id: str) -> None:
    require_incident(session, incident_id)
    status = session.scalar(
        select(IncidentLifecycleRow.status).where(IncidentLifecycleRow.incident_id == incident_id)
    )
    if status == IncidentStatus.CLOSED:
        raise conflict("The incident is closed. Reopen it to change this.")


@router.get("/incidents/{incident_id}/work", response_model=CaseWork)
def case_work(incident_id: str) -> CaseWork:
    return _work(incident_id)


@router.post("/incidents/{incident_id}/tasks", status_code=201, response_model=CaseWork)
def add_task(incident_id: str, body: TaskInput, who: CurrentIdentity) -> CaseWork:
    def work(session: Session, now):
        _open_incident(session, incident_id)
        row = CaseTaskRow(
            incident_id=incident_id,
            kind="manual",
            title=body.title,
            state="open",
            created_by=who.user,
            created_at=now,
        )
        session.add(row)
        session.flush()
        return None, {"task_id": row.task_id, "title": body.title}

    change(who, AuditEventType.CASE_TASK_ADDED, work, incident_id)
    return _work(incident_id)


@router.put("/incidents/{incident_id}/tasks/{task_id}", response_model=CaseWork)
def change_task(incident_id: str, task_id: int, body: TaskChange, who: CurrentIdentity) -> CaseWork:
    def work(session: Session, now):
        _open_incident(session, incident_id)
        row = session.get(CaseTaskRow, task_id, with_for_update=True)
        if row is None or row.incident_id != incident_id:
            raise missing("task", task_id)
        note = (body.note or "").strip() or None
        if body.state == "skipped" and note is None:
            raise invalid("Say why the step is skipped.")
        if (row.state, row.note) == (body.state, note):
            return None, None
        row.state, row.note = body.state, note
        row.finished_by = None if body.state == "open" else who.user
        row.finished_at = None if body.state == "open" else now
        return None, {"task_id": task_id, "state": body.state, "note": note}

    change(who, AuditEventType.CASE_TASK_CHANGED, work, incident_id)
    return _work(incident_id)


@router.post("/incidents/{incident_id}/deadlines", status_code=201, response_model=CaseWork)
def add_deadline(incident_id: str, body: DeadlineInput, who: CurrentIdentity) -> CaseWork:
    def work(session: Session, now):
        _open_incident(session, incident_id)
        due = body.starts_at + timedelta(hours=body.hours)
        row = CaseDeadlineRow(
            incident_id=incident_id,
            name=body.name,
            starts_at=body.starts_at,
            due_at=due,
            created_by=who.user,
        )
        session.add(row)
        session.flush()
        return None, {"deadline_id": row.deadline_id, "name": body.name, "due_at": due.isoformat()}

    change(who, AuditEventType.CASE_DEADLINE_CHANGED, work, incident_id)
    return _work(incident_id)


@router.post("/incidents/{incident_id}/deadlines/{deadline_id}/met", response_model=CaseWork)
def meet_deadline(incident_id: str, deadline_id: int, who: CurrentIdentity) -> CaseWork:
    """ICD sends no report to anyone. This records that a person has done it."""

    def work(session: Session, now):
        row = session.get(CaseDeadlineRow, deadline_id, with_for_update=True)
        if row is None or row.incident_id != incident_id:
            raise missing("deadline", deadline_id)
        if row.met_at is not None:
            raise conflict(f"{row.met_by} recorded this already.")
        row.met_at, row.met_by = now, who.user
        breach.duty_met(session, row, now, who.user)
        details = {"deadline_id": deadline_id, "name": row.name, "in_time": now <= row.due_at}
        return None, details

    change(who, AuditEventType.CASE_DEADLINE_CHANGED, work, incident_id)
    return _work(incident_id)


# ---- playbooks -------------------------------------------------------------------------------


class PlaybookStep(_Contract):
    kind: StepKind = "manual"
    title: Line


class PlaybookScope(_Contract):
    """Which incidents a playbook is offered for. Empty lists: any."""

    incident_types: list[Short] = Field(default=[], max_length=30)
    min_level: RiskLevel | None = None


class PlaybookInput(_Contract):
    name: Short
    description: Written
    applies_to: PlaybookScope
    steps: list[PlaybookStep] = Field(min_length=1, max_length=40)
    enabled: bool = True


class PlaybookUpdate(PlaybookInput):
    version: int = Field(ge=1, description="The version being changed; refused when it is old.")


class Playbook(PlaybookInput):
    playbook_id: Id
    version: int
    updated_by: NonEmptyStr
    updated_at: UtcDatetime
    runs: Count
    finished_runs: Count = Field(description="Runs without an open step.")


class PlaybookList(_Contract):
    items: list[Playbook]


class PlaybookStart(_Contract):
    playbook_id: Id


def _playbooks(session: Session, *where) -> list[Playbook]:
    rows = session.scalars(select(PlaybookRow).where(*where).order_by(PlaybookRow.name)).all()
    runs = dict(
        session.execute(
            select(PlaybookRunRow.playbook_id, func.count()).group_by(PlaybookRunRow.playbook_id)
        ).all()
    )
    unfinished = dict(
        session.execute(
            select(PlaybookRunRow.playbook_id, func.count(func.distinct(PlaybookRunRow.run_id)))
            .join(CaseTaskRow, CaseTaskRow.run_id == PlaybookRunRow.run_id)
            .where(CaseTaskRow.state == "open")
            .group_by(PlaybookRunRow.playbook_id)
        ).all()
    )
    return [
        Playbook(
            **fields(Playbook, row, "runs", "finished_runs"),
            runs=runs.get(row.playbook_id, 0),
            finished_runs=runs.get(row.playbook_id, 0) - unfinished.get(row.playbook_id, 0),
        )
        for row in rows
    ]


@router.get("/playbooks", response_model=PlaybookList)
def list_playbooks(
    incident_id: Annotated[
        str | None, Query(max_length=128, description="Only the ones offered for this incident.")
    ] = None,
) -> PlaybookList:
    with Session(get_engine()) as session:
        if incident_id is None:
            return PlaybookList(items=_playbooks(session))
        incident = session.get(IncidentRow, incident_id)
        if incident is None:
            raise missing("incident", incident_id)
        found = _playbooks(session, PlaybookRow.enabled)
    levels = [level.value for level in RiskLevel]  # low, medium, high

    def fits(playbook: Playbook) -> bool:
        scope = playbook.applies_to
        kind = (incident.incident_type or "").casefold()
        if scope.incident_types and not any(t.casefold() in kind for t in scope.incident_types):
            return False
        if scope.min_level is None:
            return True
        return incident.risk_level is not None and levels.index(
            incident.risk_level
        ) >= levels.index(scope.min_level)

    return PlaybookList(items=[p for p in found if fits(p)])


@router.get("/playbooks/{playbook_id}", response_model=Playbook)
def get_playbook(playbook_id: str) -> Playbook:
    with Session(get_engine()) as session:
        found = _playbooks(session, PlaybookRow.playbook_id == playbook_id)
    if not found:
        raise missing("playbook", playbook_id)
    return found[0]


def _content(body: PlaybookInput) -> dict:
    return body.model_dump(mode="json", include=set(PlaybookInput.model_fields))


@router.post("/playbooks", status_code=201, response_model=Playbook)
def create_playbook(body: PlaybookInput, who: CurrentIdentity) -> Playbook:
    base = re.sub(r"[^a-z0-9]+", "-", body.name.lower()).strip("-")[:50] or "playbook"

    def work(session: Session, now):
        taken = set(
            session.scalars(
                select(PlaybookRow.playbook_id).where(PlaybookRow.playbook_id.startswith(base))
            )
        )
        name, number = base, 2
        while name in taken:
            name, number = f"{base}-{number}", number + 1
        session.add(
            PlaybookRow(
                playbook_id=name, version=1, updated_by=who.user, updated_at=now, **_content(body)
            )
        )
        return name, {"playbook_id": name, "version": 1, "steps": len(body.steps)}

    return get_playbook(change(who, AuditEventType.PLAYBOOK_CHANGED, work))


@router.put("/playbooks/{playbook_id}", response_model=Playbook)
def update_playbook(playbook_id: str, body: PlaybookUpdate, who: CurrentIdentity) -> Playbook:
    """Runs that have started keep the steps they started with."""

    def work(session: Session, now):
        row = session.get(PlaybookRow, playbook_id, with_for_update=True)
        if row is None:
            raise missing("playbook", playbook_id)
        if row.version != body.version:
            raise conflict(f"{row.updated_by} changed this playbook. Open it again.")
        for name, value in _content(body).items():
            setattr(row, name, value)
        row.version += 1
        row.updated_by, row.updated_at = who.user, now
        return None, {
            "playbook_id": playbook_id,
            "version": row.version,
            "steps": len(body.steps),
            "enabled": body.enabled,
        }

    change(who, AuditEventType.PLAYBOOK_CHANGED, work)
    return get_playbook(playbook_id)


@router.post("/incidents/{incident_id}/playbooks", status_code=201, response_model=CaseWork)
def start_playbook(incident_id: str, body: PlaybookStart, who: CurrentIdentity) -> CaseWork:
    """Adds the steps as tasks. It starts no action: a decision step leads to the decision page."""

    def work(session: Session, now):
        _open_incident(session, incident_id)
        playbook = session.get(PlaybookRow, body.playbook_id)
        if playbook is None or not playbook.enabled:
            raise missing("playbook in use", body.playbook_id)
        again = (
            select(PlaybookRunRow.run_id)
            .join(CaseTaskRow, CaseTaskRow.run_id == PlaybookRunRow.run_id)
            .where(
                PlaybookRunRow.incident_id == incident_id,
                PlaybookRunRow.playbook_id == body.playbook_id,
                CaseTaskRow.state == "open",
            )
            .limit(1)
        )
        if session.scalar(again):
            raise conflict("This playbook is already running on this incident.")
        run = PlaybookRunRow(
            playbook_id=playbook.playbook_id,
            playbook_version=playbook.version,
            name=playbook.name,
            incident_id=incident_id,
            started_by=who.user,
            started_at=now,
        )
        session.add(run)
        session.flush()
        for step in playbook.steps:
            session.add(
                CaseTaskRow(
                    incident_id=incident_id,
                    run_id=run.run_id,
                    kind=step["kind"],
                    title=step["title"],
                    state="open",
                    created_by=who.user,
                    created_at=now,
                )
            )
            session.flush()  # the steps keep their order by task_id
        return None, {
            "run_id": run.run_id,
            "playbook_id": playbook.playbook_id,
            "version": playbook.version,
        }

    change(who, AuditEventType.PLAYBOOK_STARTED, work, incident_id)
    return _work(incident_id)


# ---- shift handover --------------------------------------------------------------------------


class Handover(_Contract):
    handover_id: int
    author: NonEmptyStr
    starts_at: UtcDatetime
    ends_at: UtcDatetime
    summary: NonEmptyStr
    figures: dict[str, int] = Field(description="Counted by ICD when it was written.")
    created_at: UtcDatetime


class HandoverList(_Contract):
    items: list[Handover]
    now: dict[str, int] = Field(description="The same figures now, for the last 8 hours.")


class HandoverInput(_Contract):
    starts_at: UtcDatetime
    ends_at: UtcDatetime
    summary: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]


def _figures(session: Session, start: datetime, end: datetime) -> dict[str, int]:
    status = func.coalesce(IncidentLifecycleRow.status, IncidentStatus.NEW.value)
    joined = (
        select(func.count())
        .select_from(IncidentRow)
        .outerjoin(
            IncidentLifecycleRow, IncidentLifecycleRow.incident_id == IncidentRow.incident_id
        )
        .outerjoin(IncidentCaseRow, IncidentCaseRow.incident_id == IncidentRow.incident_id)
    )
    is_open = status.not_in(FINISHED)

    def count(query) -> int:
        return session.scalar(query) or 0

    return {
        "new_incidents": count(joined.where(IncidentRow.created_at.between(start, end))),
        "decisions": count(
            select(func.count())
            .select_from(AuditRow)
            .where(
                AuditRow.event_type == AuditEventType.DECISION_RECORDED.value,
                AuditRow.result == "success",
                AuditRow.occurred_at.between(start, end),
            )
        ),
        "open_incidents": count(joined.where(is_open)),
        "awaiting_decision": count(
            joined.where(
                status.in_(
                    (IncidentStatus.AWAITING_HUMAN_DECISION.value, IncidentStatus.ESCALATED.value)
                )
            )
        ),
        "without_owner": count(joined.where(is_open, IncidentCaseRow.assignee.is_(None))),
        "open_tasks": count(
            select(func.count()).select_from(CaseTaskRow).where(CaseTaskRow.state == "open")
        ),
    }


def _handovers() -> HandoverList:
    from app.jobs.queue import utcnow

    now = utcnow()
    with Session(get_engine()) as session:
        rows = session.scalars(
            select(ShiftHandoverRow).order_by(ShiftHandoverRow.handover_id.desc()).limit(50)
        ).all()
        figures = _figures(session, now - timedelta(hours=8), now)
    return HandoverList(items=[Handover(**fields(Handover, r)) for r in rows], now=figures)


@router.get("/shifts", response_model=HandoverList)
def list_handovers() -> HandoverList:
    return _handovers()


@router.post("/shifts", status_code=201, response_model=HandoverList)
def write_handover(body: HandoverInput, who: CurrentIdentity) -> HandoverList:
    if not timedelta(0) < body.ends_at - body.starts_at <= timedelta(hours=24):
        raise invalid("A shift ends after it starts, and takes at most 24 hours.")

    def work(session: Session, now):
        row = ShiftHandoverRow(
            author=who.user,
            starts_at=body.starts_at,
            ends_at=body.ends_at,
            summary=body.summary,
            figures=_figures(session, body.starts_at, body.ends_at),
            created_at=now,
        )
        session.add(row)
        session.flush()
        return None, {"handover_id": row.handover_id, "length": len(body.summary)}

    change(who, AuditEventType.SHIFT_HANDED_OVER, work)
    return _handovers()


# ---- saved views -----------------------------------------------------------------------------

ViewPage = Literal["alerts", "incidents", "hunt", "review", "cases"]
MAX_VIEWS = 50


class SavedView(_Contract):
    view_id: int
    page: ViewPage
    name: NonEmptyStr
    query: str = Field(description="The filters, as they stand in the address.")
    shared: bool
    owner: NonEmptyStr


class SavedViewList(_Contract):
    items: list[SavedView]


class SavedViewInput(_Contract):
    page: ViewPage
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    query: Annotated[str, Field(max_length=2000)]
    shared: bool = False


def _views(who: CurrentIdentity, page: str) -> SavedViewList:
    with Session(get_engine()) as session:
        rows = session.scalars(
            select(SavedViewRow)
            .where(
                SavedViewRow.page == page,
                or_(SavedViewRow.owner == who.user, SavedViewRow.shared),
            )
            .order_by(SavedViewRow.name, SavedViewRow.view_id)
        ).all()
    return SavedViewList(items=[SavedView(**fields(SavedView, r)) for r in rows])


@router.get("/saved-views", response_model=SavedViewList)
def list_views(page: ViewPage, who: CurrentIdentity) -> SavedViewList:
    return _views(who, page)


@router.post("/saved-views", status_code=201, response_model=SavedViewList)
def save_view(body: SavedViewInput, who: CurrentIdentity) -> SavedViewList:
    """Only filters are saved, no log data, so this leaves no audit record."""
    from app.jobs.queue import utcnow

    with Session(get_engine()) as session, session.begin():
        mine = SavedViewRow.owner == who.user
        if (session.scalar(select(func.count()).where(mine)) or 0) >= MAX_VIEWS:
            raise conflict(f"You have {MAX_VIEWS} saved views. Remove one first.")
        same = select(SavedViewRow).where(
            mine, SavedViewRow.page == body.page, SavedViewRow.name == body.name
        )
        if session.scalar(same) is not None:
            raise conflict("You have a view with this name already.")
        session.add(SavedViewRow(owner=who.user, created_at=utcnow(), **body.model_dump()))
    return _views(who, body.page)


@router.delete("/saved-views/{view_id}", response_model=SavedViewList)
def remove_view(view_id: int, who: CurrentIdentity) -> SavedViewList:
    with Session(get_engine()) as session, session.begin():
        row = session.get(SavedViewRow, view_id)
        tidies = allowed(who.role, Permission.MANAGE_SOC) and row is not None and row.shared
        if row is None or (row.owner != who.user and not tidies):
            raise missing("saved view", view_id)
        page = row.page
        session.delete(row)
    return _views(who, page)
