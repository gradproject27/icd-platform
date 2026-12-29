"""Case data of an incident (migration 0015). An incident is the case: there is no second object
with a second status. The history of every change is in the audit trail."""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Identity,
    Index,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

Timestamp = DateTime(timezone=True)


class IncidentCaseRow(Base):
    """No row: nobody has worked on the incident yet."""

    __tablename__ = "incident_cases"
    __table_args__ = (
        CheckConstraint(
            "verdict IN ('true_positive', 'benign_true_positive', 'false_positive')",
            name="incident_cases_verdict",
        ),
        CheckConstraint(
            "(verdict IS NULL) = (verdict_by IS NULL) AND (verdict IS NULL) = (verdict_at IS NULL)",
            name="incident_cases_verdict_complete",
        ),
    )

    incident_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    assignee: Mapped[str | None] = mapped_column(String(64), index=True)
    assigned_at: Mapped[datetime | None] = mapped_column(Timestamp)
    verdict: Mapped[str | None] = mapped_column(String(32))
    verdict_reason: Mapped[str | None] = mapped_column(Text)
    verdict_by: Mapped[str | None] = mapped_column(String(64))
    verdict_at: Mapped[datetime | None] = mapped_column(Timestamp)
    updated_at: Mapped[datetime] = mapped_column(Timestamp)


class CaseNoteRow(Base):
    """Append-only: UPDATE and DELETE are refused by a trigger."""

    __tablename__ = "case_notes"
    __table_args__ = (Index("case_notes_by_incident", "incident_id", "note_id"),)

    note_id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    incident_id: Mapped[str] = mapped_column(String(128))
    author: Mapped[str] = mapped_column(String(64))
    author_role: Mapped[str] = mapped_column(String(32))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(Timestamp)
