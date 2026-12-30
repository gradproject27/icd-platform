"""Tables of the governance pages (migration 0022). Nothing here changes a risk or an incident."""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

Timestamp = DateTime(timezone=True)


def _key() -> Mapped[int]:
    return mapped_column(BigInteger, Identity(), primary_key=True)


class RegulationRow(Base):
    """A regulation that a person uploaded as PDF. The file itself is not kept, its text is."""

    __tablename__ = "regulations"

    regulation_id: Mapped[int] = _key()
    title: Mapped[str] = mapped_column(String(200))
    issuer: Mapped[str | None] = mapped_column(String(200))
    filename: Mapped[str] = mapped_column(String(255))
    sha256: Mapped[str] = mapped_column(String(64), unique=True)
    pages: Mapped[int] = mapped_column(Integer)
    added_by: Mapped[str] = mapped_column(String(64))
    added_at: Mapped[datetime] = mapped_column(Timestamp)


class RegulationClauseRow(Base):
    """One article of an uploaded regulation, with its page and the duties found in it."""

    __tablename__ = "regulation_clauses"
    __table_args__ = (
        UniqueConstraint("regulation_id", "ref", name="regulation_clauses_ref"),
        CheckConstraint("state IN ('found', 'confirmed', 'rejected')", name="regulation_state"),
        CheckConstraint(
            "(state = 'found') = (reviewed_by IS NULL) "
            "AND (reviewed_by IS NULL) = (reviewed_at IS NULL)",
            name="regulation_reviewed",
        ),
    )

    clause_id: Mapped[int] = _key()
    regulation_id: Mapped[int] = mapped_column(
        ForeignKey("regulations.regulation_id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)
    ref: Mapped[str] = mapped_column(String(64))  # "Article 7"
    page: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    duties: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    state: Mapped[str] = mapped_column(String(16))
    reviewed_by: Mapped[str | None] = mapped_column(String(64))
    reviewed_at: Mapped[datetime | None] = mapped_column(Timestamp)


class ClauseLinkRow(Base):
    """A person says that a control helps to meet a clause of an uploaded regulation."""

    __tablename__ = "clause_links"

    clause: Mapped[str] = mapped_column(String(128), primary_key=True)
    control: Mapped[str] = mapped_column(String(32), primary_key=True)
    reason: Mapped[str] = mapped_column(Text)
    linked_by: Mapped[str] = mapped_column(String(64))
    linked_at: Mapped[datetime] = mapped_column(Timestamp)


class ClauseMappingRow(Base):
    """A mapping between two standards that a person proposed or decided. The proposals of the
    library are in library.toml; a row of the same pair holds the decision about one."""

    __tablename__ = "clause_mappings"
    __table_args__ = (
        CheckConstraint(
            "relation IN ('equivalent', 'overlapping', 'partial', 'conflicting')",
            name="clause_mappings_relation",
        ),
        CheckConstraint(
            "state IN ('proposed', 'approved', 'rejected')", name="clause_mappings_state"
        ),
        CheckConstraint(
            "(state = 'proposed') = (decided_by IS NULL) "
            "AND (decided_by IS NULL) = (decision IS NULL)",
            name="clause_mappings_decided",
        ),
        CheckConstraint(
            "decided_by IS NULL OR proposed_by IS NULL OR decided_by <> proposed_by",
            name="clause_mappings_second_person",
        ),
    )

    source: Mapped[str] = mapped_column(String(128), primary_key=True)
    target: Mapped[str] = mapped_column(String(128), primary_key=True)
    relation: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str] = mapped_column(Text)
    difference: Mapped[str | None] = mapped_column(Text)
    proposed_by: Mapped[str | None] = mapped_column(String(64))  # null: ICD's library
    proposed_at: Mapped[datetime | None] = mapped_column(Timestamp)
    state: Mapped[str] = mapped_column(String(16))
    decided_by: Mapped[str | None] = mapped_column(String(64))
    decided_at: Mapped[datetime | None] = mapped_column(Timestamp)
    decision: Mapped[str | None] = mapped_column(Text)


class PolicyRow(Base):
    """A document of one of the three tiers for one control."""

    __tablename__ = "policies"
    __table_args__ = (
        UniqueConstraint("control", "tier", name="policies_one_per_tier"),
        CheckConstraint("tier IN ('policy', 'standard', 'procedure')", name="policies_tier"),
        CheckConstraint(
            "approved_by IS NULL OR approved_by <> written_by", name="policies_second_person"
        ),
        CheckConstraint("(approved_by IS NULL) = (approved_at IS NULL)", name="policies_approved"),
    )

    policy_id: Mapped[int] = _key()
    control: Mapped[str] = mapped_column(String(32))
    tier: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text)
    clauses: Mapped[list[str]] = mapped_column(JSONB)
    version: Mapped[int] = mapped_column(Integer)
    written_by: Mapped[str] = mapped_column(String(64))
    written_at: Mapped[datetime] = mapped_column(Timestamp)
    approved_by: Mapped[str | None] = mapped_column(String(64))
    approved_at: Mapped[datetime | None] = mapped_column(Timestamp)


class AiModelRow(Base):
    """What people have written and approved about an AI model (M08-04)."""

    __tablename__ = "ai_models"
    __table_args__ = (
        CheckConstraint(
            "approved_by IS NULL OR approved_by <> written_by", name="ai_models_second_person"
        ),
        CheckConstraint("(approved_by IS NULL) = (approved_at IS NULL)", name="ai_models_approved"),
    )

    model_id: Mapped[str] = mapped_column(String(200), primary_key=True)
    owner: Mapped[str] = mapped_column(String(120))
    purpose: Mapped[str] = mapped_column(Text)
    data: Mapped[str] = mapped_column(Text)
    limits: Mapped[str] = mapped_column(Text)
    injection: Mapped[str] = mapped_column(Text)
    laws: Mapped[str] = mapped_column(Text)
    prompt_version: Mapped[str | None] = mapped_column(String(64))
    version: Mapped[int] = mapped_column(Integer)
    written_by: Mapped[str] = mapped_column(String(64))
    written_at: Mapped[datetime] = mapped_column(Timestamp)
    approved_by: Mapped[str | None] = mapped_column(String(64))
    approved_at: Mapped[datetime | None] = mapped_column(Timestamp)


class ControlOptionRow(Base):
    """Something the company could buy or do, its cost, and the risks it would lower (M11-02)."""

    __tablename__ = "control_options"
    __table_args__ = (CheckConstraint("cost >= 0", name="control_options_cost"),)

    option_id: Mapped[int] = _key()
    title: Mapped[str] = mapped_column(String(300))
    cost: Mapped[int] = mapped_column(Integer)
    effects: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)  # risk_id, level_after
    reason: Mapped[str] = mapped_column(Text)
    added_by: Mapped[str] = mapped_column(String(64))
    added_at: Mapped[datetime] = mapped_column(Timestamp)
