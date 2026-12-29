"""Who owns an incident, its notes and its verdict. Every change is one transaction with its
audit record (the audit lock comes first, app/audit/log.py)."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.audit.log import append_audit, lock_audit
from app.auth.models import UserRow
from app.auth.permissions import Permission, allowed
from app.auth.service import Identity
from app.cases.models import CaseNoteRow, IncidentCaseRow
from app.contracts import AuditEventType, IncidentStatus, UserRole
from app.response.models import IncidentLifecycleRow


class Verdict(StrEnum):
    """What the incident turned out to be."""

    TRUE_POSITIVE = "true_positive"  # a real attack
    BENIGN_TRUE_POSITIVE = "benign_true_positive"  # it happened, and it was allowed
    FALSE_POSITIVE = "false_positive"  # the detection was wrong


class CaseConflict(Exception):
    """Someone else changed the case first. The message says how it is now."""


class CaseClosed(Exception):
    """The incident is closed; its owner and verdict change only after it is reopened."""


class CannotOwn(ValueError):
    """The named account cannot work on incidents."""


def _row(session: Session, incident_id: str, now: datetime) -> IncidentCaseRow:
    """The case row, locked. The audit lock is held, so two callers cannot both create it."""
    row = session.get(IncidentCaseRow, incident_id, with_for_update=True)
    if row is None:
        row = IncidentCaseRow(incident_id=incident_id, updated_at=now)
        session.add(row)
    return row


def _check_open(session: Session, incident_id: str) -> None:
    """Closing also takes the audit lock, so the status cannot change under the caller."""
    status = session.scalar(
        select(IncidentLifecycleRow.status).where(IncidentLifecycleRow.incident_id == incident_id)
    )
    if status == IncidentStatus.CLOSED:
        raise CaseClosed(incident_id)


def _check_owner(session: Session, name: str) -> None:
    user = session.get(UserRow, name)
    if user is None or user.disabled or not allowed(UserRole(user.role), Permission.WORK_CASES):
        raise CannotOwn(f"{name} is not an active Security Analyst or Security Manager.")


def assign(
    engine: Engine,
    incident_id: str,
    assignee: str | None,
    expected: str | None,
    now: datetime,
    who: Identity,
) -> None:
    """Give the incident to someone, or to nobody. `expected` is the owner that the caller saw:
    if it is not the owner any more, nothing changes, so two people never both think they own it."""
    with Session(engine) as session, session.begin():
        lock_audit(session)
        _check_open(session, incident_id)
        if assignee is not None and assignee != who.user:
            _check_owner(session, assignee)
        row = _row(session, incident_id, now)
        if row.assignee != expected:
            raise CaseConflict(
                f"{row.assignee} owns this incident now."
                if row.assignee
                else "Nobody owns this incident any more."
            )
        if row.assignee == assignee:
            return
        previous, row.assignee = row.assignee, assignee
        row.assigned_at = now if assignee else None
        row.updated_at = now
        append_audit(
            session,
            now,
            AuditEventType.CASE_ASSIGNED,
            {"previous": previous, "assignee": assignee},
            incident_id=incident_id,
            actor=who.user,
            role=who.role,
        )


def add_note(engine: Engine, incident_id: str, body: str, now: datetime, who: Identity) -> int:
    with Session(engine) as session, session.begin():
        lock_audit(session)
        note = CaseNoteRow(
            incident_id=incident_id,
            author=who.user,
            author_role=who.role.value,
            body=body,
            created_at=now,
        )
        session.add(note)
        session.flush()
        append_audit(
            session,
            now,
            AuditEventType.CASE_NOTE_ADDED,
            {"note_id": note.note_id, "length": len(body)},
            incident_id=incident_id,
            actor=who.user,
            role=who.role,
        )
        return note.note_id


def write_verdict(
    session: Session,
    incident_id: str,
    verdict: Verdict | None,
    reason: str | None,
    now: datetime,
    who: Identity,
) -> None:
    """Inside the caller's transaction, which already holds the audit lock."""
    row = _row(session, incident_id, now)
    previous = row.verdict
    row.verdict = verdict.value if verdict else None
    row.verdict_reason = reason
    row.verdict_by = who.user if verdict else None
    row.verdict_at = now if verdict else None
    row.updated_at = now
    append_audit(
        session,
        now,
        AuditEventType.CASE_VERDICT_RECORDED,
        {"previous": previous, "verdict": row.verdict, "reason": reason},
        incident_id=incident_id,
        actor=who.user,
        role=who.role,
    )


def set_verdict(
    engine: Engine, incident_id: str, verdict: Verdict, reason: str, now: datetime, who: Identity
) -> None:
    with Session(engine) as session, session.begin():
        lock_audit(session)
        _check_open(session, incident_id)
        write_verdict(session, incident_id, verdict, reason, now, who)


def notes_of(engine: Engine, incident_id: str) -> list[CaseNoteRow]:
    with Session(engine) as session:
        return list(
            session.scalars(
                select(CaseNoteRow)
                .where(CaseNoteRow.incident_id == incident_id)
                .order_by(CaseNoteRow.note_id)
            )
        )
