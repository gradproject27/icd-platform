"""Write an audit record (P0-06). Every part of the platform writes through append_audit.

The record, its chain row and the change it describes are one transaction. Writers take one
database lock first, so the chain has one order; a transaction that also locks other rows must
call lock_audit before it does, or two of them could wait for each other.
"""

import uuid
from datetime import datetime

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.audit.chain import GENESIS, RECORD_FIELDS, record_hash
from app.audit.models import AuditChainRow
from app.contracts import AuditEventType, AuditRecord, AuditResult, UserRole
from app.contracts.audit import SIMULATED_EVENT_TYPES
from app.contracts.common import JsonScalar
from app.response.models import AuditRow

SYSTEM = "system"
Details = dict[str, JsonScalar]


def lock_audit(session: Session) -> None:
    """Wait for the audit chain; held until the transaction ends. Safe to call twice."""
    session.execute(text("SELECT pg_advisory_xact_lock(hashtext('icd.audit_chain'))"))


def append_audit(
    session: Session,
    now: datetime,
    event_type: AuditEventType,
    details: Details,
    *,
    incident_id: str | None = None,
    actor: str = SYSTEM,
    role: UserRole | None = None,
    result: AuditResult = AuditResult.SUCCESS,
    record_id: str | None = None,
) -> AuditRecord:
    """Validate against the AuditRecord contract, append, and chain (C-14, NFR-SF-07)."""
    record = AuditRecord(
        record_id=record_id or f"aud-{uuid.uuid4().hex}",
        occurred_at=now,
        event_type=event_type,
        actor=actor,
        actor_role=role,
        incident_id=incident_id,
        result=result,
        simulated=event_type in SIMULATED_EVENT_TYPES,
        details=details,
    )
    lock_audit(session)
    row = AuditRow(
        record_id=record.record_id,
        occurred_at=record.occurred_at,
        event_type=record.event_type.value,
        actor=record.actor,
        actor_role=record.actor_role.value if record.actor_role else None,
        incident_id=record.incident_id,
        result=record.result.value,
        simulated=record.simulated,
        details=dict(record.details),
    )
    session.add(row)
    session.flush()
    session.refresh(row)  # hash what the database holds: JSONB may write a number differently
    head = session.execute(
        select(AuditChainRow.position, AuditChainRow.record_hash)
        .order_by(AuditChainRow.position.desc())
        .limit(1)
    ).first()
    position, previous = (head.position + 1, head.record_hash) if head else (1, GENESIS)
    values = {name: getattr(row, name) for name in RECORD_FIELDS}
    session.add(
        AuditChainRow(
            position=position,
            seq=row.seq,
            previous_hash=previous,
            record_hash=record_hash(position, row.seq, previous, values),
            backfilled=False,
        )
    )
    session.flush()
    return record
