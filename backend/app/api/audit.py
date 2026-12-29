"""The whole audit trail, and its check (P0-06). Reads only: nothing here can change a record."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Path, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.verify import verify
from app.contracts import AuditEventType, AuditRecord
from app.db import get_engine
from app.jobs.queue import utcnow
from app.response.engine import record_of
from app.response.models import AuditRow

router = APIRouter(prefix="/audit")


class AuditRecordItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    seq: int
    record: AuditRecord


class AuditPage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[AuditRecordItem]
    next_before: int | None


class AuditVerification(BaseModel):
    """`intact` covers the records inside the chain. Records cut off at the end need a checkpoint
    kept outside this system (python -m app.audit verify --checkpoint)."""

    model_config = ConfigDict(extra="forbid")

    intact: bool
    checked: int
    backfilled: int
    head_position: int
    head_hash: str
    problems: list[str]
    verified_at: datetime


@router.get("/records", response_model=AuditPage)
def records(
    event_type: AuditEventType | None = None,
    actor: Annotated[str | None, Query(max_length=128)] = None,
    before: Annotated[int | None, Query(ge=1)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> AuditPage:
    """Newest first; `before` is next_before of the page before."""
    query = select(AuditRow)
    if event_type is not None:
        query = query.where(AuditRow.event_type == event_type.value)
    if actor is not None:
        query = query.where(AuditRow.actor == actor)
    if before is not None:
        query = query.where(AuditRow.seq < before)
    with Session(get_engine()) as session:
        rows = session.scalars(query.order_by(AuditRow.seq.desc()).limit(limit + 1)).all()
    page = rows[:limit]
    return AuditPage(
        items=[
            AuditRecordItem(seq=r.seq, record=AuditRecord.model_validate(record_of(r)))
            for r in page
        ],
        next_before=page[-1].seq if len(rows) > limit else None,
    )


class ExportCheck(BaseModel):
    """Whether an incident report with this SHA-256 was exported from here, and by whom."""

    model_config = ConfigDict(extra="forbid")

    known: bool
    record: AuditRecord | None


@router.get("/exports/{sha256}", response_model=ExportCheck)
def check_export(sha256: Annotated[str, Path(pattern=r"^[0-9a-f]{64}$")]) -> ExportCheck:
    with Session(get_engine()) as session:
        row = session.scalars(
            select(AuditRow)
            .where(
                AuditRow.event_type == AuditEventType.INCIDENT_REPORT_EXPORTED.value,
                AuditRow.details["sha256"].astext == sha256,
            )
            .order_by(AuditRow.seq)
            .limit(1)
        ).first()
    record = AuditRecord.model_validate(record_of(row)) if row is not None else None
    return ExportCheck(known=record is not None, record=record)


@router.get("/verification", response_model=AuditVerification)
def verification() -> AuditVerification:
    result = verify(get_engine())
    return AuditVerification(
        intact=result.ok,
        checked=result.checked,
        backfilled=result.backfilled,
        head_position=result.head_position,
        head_hash=result.head_hash,
        problems=result.problems,
        verified_at=utcnow(),
    )
