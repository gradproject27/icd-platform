"""What the console modules share: shapes, time windows, and one write with its audit record."""

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import Query
from pydantic import Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import ApiException
from app.api.schemas import ErrorCode
from app.audit.log import Details, append_audit, lock_audit
from app.auth.service import Identity
from app.contracts import AuditEventType, IncidentStatus
from app.db import get_engine
from app.incidents.models import IncidentRow
from app.jobs.queue import utcnow

FINISHED = (IncidentStatus.RESOLVED.value, IncidentStatus.CLOSED.value)
Count = Annotated[int, Field(ge=0)]
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Line = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
Written = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
MAX_HOURS = 24 * 366
Hours = Annotated[
    int | None, Query(ge=1, le=MAX_HOURS, description="Only the last hours; default everything.")
]


def since(hours: int | None) -> datetime | None:
    return None if hours is None else utcnow() - timedelta(hours=hours)


def missing(what: str, item: object) -> ApiException:
    return ApiException(404, ErrorCode.NOT_FOUND, f"No {what} with ID {item} exists.")


def conflict(text: str) -> ApiException:
    return ApiException(409, ErrorCode.CONFLICT, text)


def invalid(text: str) -> ApiException:
    return ApiException(422, ErrorCode.VALIDATION_ERROR, text)


def require_incident(session: Session, incident_id: str) -> None:
    known = select(IncidentRow.incident_id).where(IncidentRow.incident_id == incident_id)
    if session.scalar(known) is None:
        raise missing("incident", incident_id)


def change[T](
    who: Identity,
    event_type: AuditEventType,
    work: Callable[[Session, datetime], tuple[T, Details | None]],
    incident_id: str | None = None,
) -> T:
    """Run `work` in one transaction with the audit record of its details. With details None
    nothing was changed, and nothing is recorded."""
    now = utcnow()
    with Session(get_engine(), expire_on_commit=False) as session, session.begin():
        lock_audit(session)
        result, details = work(session, now)
        if details is not None:
            append_audit(
                session, now, event_type, details,
                incident_id=incident_id, actor=who.user, role=who.role,
            )  # fmt: skip
        return result
