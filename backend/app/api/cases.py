"""Case work on an incident: owner, notes, verdict, reopening, related incidents and the report."""

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter
from pydantic import Field, StringConstraints
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.errors import ApiException
from app.api.incidents import EngineDep, _incident_row, _summaries
from app.api.schemas import ErrorCode, IncidentSummary
from app.audit.log import append_audit
from app.auth.access import CurrentIdentity
from app.auth.models import UserRow
from app.auth.permissions import MATRIX, Permission
from app.cases import store
from app.cases.models import IncidentCaseRow
from app.cases.report import build_report, digest_of
from app.cases.store import CannotOwn, CaseClosed, CaseConflict, Verdict
from app.contracts import AuditEventType, UserRole
from app.contracts.common import Id, NonEmptyStr, UtcDatetime, _Contract
from app.db import get_engine
from app.incidents.models import IncidentEventRow, IncidentRow
from app.jobs.queue import utcnow
from app.models import EventRow
from app.response.lifecycle import TransitionRefused

router = APIRouter()

Written = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
MAX_RELATED = 20


class CaseNote(_Contract):
    note_id: int
    author: NonEmptyStr
    author_role: UserRole
    body: NonEmptyStr
    created_at: UtcDatetime


class CaseFile(_Contract):
    """The case work of one incident. All null and no notes: nobody has worked on it yet."""

    incident_id: Id
    assignee: str | None
    assigned_at: UtcDatetime | None
    verdict: Verdict | None
    verdict_reason: str | None
    verdict_by: str | None
    verdict_at: UtcDatetime | None
    notes: list[CaseNote] = Field(description="Oldest first. A note is never changed or removed.")


class AssignRequest(_Contract):
    assignee: Annotated[str, StringConstraints(max_length=64)] | None = Field(
        description="An active Security Analyst or Security Manager; null gives it to nobody."
    )
    expected: str | None = Field(description="The owner that the page showed; 409 when it changed.")


class NoteRequest(_Contract):
    body: Written


class VerdictRequest(_Contract):
    verdict: Verdict
    reason: Reason


class ReopenRequest(_Contract):
    comment: Reason


class CaseOwners(_Contract):
    items: list[NonEmptyStr] = Field(description="Accounts that can own an incident.")


class RelatedIncident(_Contract):
    summary: IncidentSummary
    shared: list[NonEmptyStr] = Field(description="Hosts, accounts and source IPs in common.")


class RelatedIncidents(_Contract):
    items: list[RelatedIncident] = Field(
        description="Other incidents whose suspicious events share a value, most shared first."
    )


class ReportExport(_Contract):
    """`content` is the report file, byte for byte. Its SHA-256 is `sha256` and is in the audit
    trail, so a copy can be checked at any time (GET /audit/exports/{sha256})."""

    filename: NonEmptyStr
    sha256: NonEmptyStr
    record_id: Id
    content: NonEmptyStr


def _require(incident_id: str) -> None:
    with Session(get_engine()) as session:
        _incident_row(session, incident_id)


def _change(change: Callable[[], object]) -> None:
    try:
        change()
    except CaseConflict as exc:
        raise ApiException(409, ErrorCode.CONFLICT, str(exc)) from None
    except CaseClosed:
        raise ApiException(
            409, ErrorCode.CONFLICT, "The incident is closed. Reopen it to change this."
        ) from None
    except CannotOwn as exc:
        raise ApiException(422, ErrorCode.VALIDATION_ERROR, str(exc)) from None


def _case(incident_id: str) -> CaseFile:
    engine = get_engine()
    with Session(engine) as session:
        row = session.get(IncidentCaseRow, incident_id)
    names = set(CaseFile.model_fields) - {"incident_id", "notes"}
    return CaseFile(
        incident_id=incident_id,
        **{name: getattr(row, name) if row else None for name in names},
        notes=[
            CaseNote(**{name: getattr(note, name) for name in CaseNote.model_fields})
            for note in store.notes_of(engine, incident_id)
        ],
    )


@router.get("/case-owners", response_model=CaseOwners)
def case_owners() -> CaseOwners:
    roles = [role.value for role in MATRIX[Permission.WORK_CASES]]
    with Session(get_engine()) as session:
        names = session.scalars(
            select(UserRow.username)
            .where(UserRow.role.in_(roles), ~UserRow.disabled)
            .order_by(UserRow.username)
        ).all()
    return CaseOwners(items=list(names))


@router.get("/incidents/{incident_id}/case", response_model=CaseFile)
def get_case(incident_id: str) -> CaseFile:
    _require(incident_id)
    return _case(incident_id)


@router.put("/incidents/{incident_id}/case/assignee", response_model=CaseFile)
def assign_case(incident_id: str, body: AssignRequest, who: CurrentIdentity) -> CaseFile:
    _require(incident_id)
    _change(
        lambda: store.assign(get_engine(), incident_id, body.assignee, body.expected, utcnow(), who)
    )
    return _case(incident_id)


@router.post("/incidents/{incident_id}/case/notes", status_code=201, response_model=CaseFile)
def add_case_note(incident_id: str, body: NoteRequest, who: CurrentIdentity) -> CaseFile:
    _require(incident_id)
    store.add_note(get_engine(), incident_id, body.body, utcnow(), who)
    return _case(incident_id)


@router.put("/incidents/{incident_id}/case/verdict", response_model=CaseFile)
def record_verdict(incident_id: str, body: VerdictRequest, who: CurrentIdentity) -> CaseFile:
    _require(incident_id)
    _change(
        lambda: store.set_verdict(
            get_engine(), incident_id, body.verdict, body.reason, utcnow(), who
        )
    )
    return _case(incident_id)


@router.post("/incidents/{incident_id}/reopen", response_model=IncidentSummary)
def reopen_incident(
    incident_id: str, body: ReopenRequest, response: EngineDep, who: CurrentIdentity
) -> IncidentSummary:
    """T18: back to a person's decision. The old verdict is cleared; it stays in the audit trail."""
    engine = get_engine()
    with Session(engine) as session:
        row = _incident_row(session, incident_id)

    def clear_verdict(session: Session, now) -> None:
        held = session.get(IncidentCaseRow, incident_id)
        if held is not None and held.verdict is not None:
            store.write_verdict(session, incident_id, None, "incident reopened", now, who)

    try:
        response.reopen(
            incident_id, actor=who.user, role=who.role, comment=body.comment, also=clear_verdict
        )
    except (TransitionRefused, KeyError):
        raise ApiException(
            409, ErrorCode.NOT_RESOLVED, "Only a resolved or closed incident can be reopened."
        ) from None
    return _summaries(engine, [row])[0]


@router.get("/incidents/{incident_id}/related", response_model=RelatedIncidents)
def related_incidents(incident_id: str) -> RelatedIncidents:
    """Also incidents of other uploads: correlation groups the events of one upload only."""
    engine = get_engine()
    linked = (IncidentEventRow.upload_id == EventRow.upload_id) & (
        IncidentEventRow.event_id == EventRow.event_id
    )
    columns = (EventRow.host, EventRow.src_ip, EventRow.user)
    with Session(engine) as session:
        _incident_row(session, incident_id)
        values: list[set[str]] = [set(), set(), set()]
        for row in session.execute(
            select(*columns)
            .join(IncidentEventRow, linked)
            .where(IncidentEventRow.incident_id == incident_id, EventRow.suspicious)
            .distinct()
        ):
            for found, value in zip(values, row, strict=True):
                if value is not None:
                    found.add(value)
        same = [c.in_(sorted(v)) for c, v in zip(columns, values, strict=True) if v]
        if not same:
            return RelatedIncidents(items=[])
        shared: dict[str, set[str]] = {}
        for other, *row in session.execute(
            select(IncidentEventRow.incident_id, *columns)
            .join(EventRow, linked)
            .where(EventRow.suspicious, or_(*same), IncidentEventRow.incident_id != incident_id)
            .distinct()
        ):
            common = {v for v, found in zip(row, values, strict=True) if v in found}
            shared.setdefault(other, set()).update(common)
        best = sorted(shared, key=lambda i: (-len(shared[i]), i))[:MAX_RELATED]
        rows = session.scalars(select(IncidentRow).where(IncidentRow.incident_id.in_(best))).all()
    by_id = {s.incident.incident_id: s for s in _summaries(engine, list(rows))}
    return RelatedIncidents(
        items=[RelatedIncident(summary=by_id[i], shared=sorted(shared[i])) for i in best]
    )


@router.post("/incidents/{incident_id}/report-export", response_model=ReportExport)
def export_report(incident_id: str, response: EngineDep, who: CurrentIdentity) -> ReportExport:
    """The whole incident in one file, with real names. Who exported it, and the file's SHA-256,
    go to the audit trail."""
    engine = get_engine()
    _require(incident_id)
    now = utcnow()
    content = build_report(engine, incident_id, response, now, who)
    sha256 = digest_of(content)
    with Session(engine) as session, session.begin():
        record = append_audit(
            session,
            now,
            AuditEventType.INCIDENT_REPORT_EXPORTED,
            {"sha256": sha256, "bytes": len(content.encode("utf-8"))},
            incident_id=incident_id,
            actor=who.user,
            role=who.role,
        )
    return ReportExport(
        filename=f"{incident_id}-report.json",
        sha256=sha256,
        record_id=record.record_id,
        content=content,
    )
