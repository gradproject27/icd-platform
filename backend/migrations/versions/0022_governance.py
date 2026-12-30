"""Governance: regulations, links, mappings, policies, AI models and options.

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0022"
down_revision: str | Sequence[str] | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ai_models",
        sa.Column("model_id", sa.String(length=200), nullable=False),
        sa.Column("owner", sa.String(length=120), nullable=False),
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("data", sa.Text(), nullable=False),
        sa.Column("limits", sa.Text(), nullable=False),
        sa.Column("injection", sa.Text(), nullable=False),
        sa.Column("laws", sa.Text(), nullable=False),
        sa.Column("prompt_version", sa.String(length=64), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("written_by", sa.String(length=64), nullable=False),
        sa.Column("written_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_by", sa.String(length=64), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "(approved_by IS NULL) = (approved_at IS NULL)", name="ai_models_approved"
        ),
        sa.CheckConstraint(
            "approved_by IS NULL OR approved_by <> written_by", name="ai_models_second_person"
        ),
        sa.PrimaryKeyConstraint("model_id"),
    )
    op.create_table(
        "clause_links",
        sa.Column("clause", sa.String(length=128), nullable=False),
        sa.Column("control", sa.String(length=32), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("linked_by", sa.String(length=64), nullable=False),
        sa.Column("linked_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("clause", "control"),
    )
    op.create_table(
        "clause_mappings",
        sa.Column("source", sa.String(length=128), nullable=False),
        sa.Column("target", sa.String(length=128), nullable=False),
        sa.Column("relation", sa.String(length=16), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("difference", sa.Text(), nullable=True),
        sa.Column("proposed_by", sa.String(length=64), nullable=True),
        sa.Column("proposed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("state", sa.String(length=16), nullable=False),
        sa.Column("decided_by", sa.String(length=64), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "(state = 'proposed') = (decided_by IS NULL) "
            "AND (decided_by IS NULL) = (decision IS NULL)",
            name="clause_mappings_decided",
        ),
        sa.CheckConstraint(
            "relation IN ('equivalent', 'overlapping', 'partial', 'conflicting')",
            name="clause_mappings_relation",
        ),
        sa.CheckConstraint(
            "state IN ('proposed', 'approved', 'rejected')", name="clause_mappings_state"
        ),
        sa.CheckConstraint(
            "decided_by IS NULL OR proposed_by IS NULL OR decided_by <> proposed_by",
            name="clause_mappings_second_person",
        ),
        sa.PrimaryKeyConstraint("source", "target"),
    )
    op.create_table(
        "control_options",
        sa.Column("option_id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("cost", sa.Integer(), nullable=False),
        sa.Column("effects", postgresql.JSONB(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("added_by", sa.String(length=64), nullable=False),
        sa.Column("added_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("cost >= 0", name="control_options_cost"),
        sa.PrimaryKeyConstraint("option_id"),
    )
    op.create_table(
        "policies",
        sa.Column("policy_id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("control", sa.String(length=32), nullable=False),
        sa.Column("tier", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("clauses", postgresql.JSONB(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("written_by", sa.String(length=64), nullable=False),
        sa.Column("written_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_by", sa.String(length=64), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("tier IN ('policy', 'standard', 'procedure')", name="policies_tier"),
        sa.CheckConstraint(
            "(approved_by IS NULL) = (approved_at IS NULL)", name="policies_approved"
        ),
        sa.CheckConstraint(
            "approved_by IS NULL OR approved_by <> written_by", name="policies_second_person"
        ),
        sa.PrimaryKeyConstraint("policy_id"),
        sa.UniqueConstraint("control", "tier", name="policies_one_per_tier"),
    )
    op.create_table(
        "regulations",
        sa.Column("regulation_id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("issuer", sa.String(length=200), nullable=True),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("pages", sa.Integer(), nullable=False),
        sa.Column("added_by", sa.String(length=64), nullable=False),
        sa.Column("added_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("regulation_id"),
        sa.UniqueConstraint("sha256"),
    )
    op.create_table(
        "regulation_clauses",
        sa.Column("clause_id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("regulation_id", sa.BigInteger(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("ref", sa.String(length=64), nullable=False),
        sa.Column("page", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("duties", postgresql.JSONB(), nullable=False),
        sa.Column("state", sa.String(length=16), nullable=False),
        sa.Column("reviewed_by", sa.String(length=64), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "(state = 'found') = (reviewed_by IS NULL) "
            "AND (reviewed_by IS NULL) = (reviewed_at IS NULL)",
            name="regulation_reviewed",
        ),
        sa.CheckConstraint("state IN ('found', 'confirmed', 'rejected')", name="regulation_state"),
        sa.ForeignKeyConstraint(
            ["regulation_id"], ["regulations.regulation_id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("clause_id"),
        sa.UniqueConstraint("regulation_id", "ref", name="regulation_clauses_ref"),
    )
    op.create_index(
        op.f("ix_regulation_clauses_regulation_id"),
        "regulation_clauses",
        ["regulation_id"],
        unique=False,
    )


def downgrade() -> None:

    op.drop_index(op.f("ix_regulation_clauses_regulation_id"), table_name="regulation_clauses")
    op.drop_table("regulation_clauses")
    op.drop_table("regulations")
    op.drop_table("policies")
    op.drop_table("control_options")
    op.drop_table("clause_mappings")
    op.drop_table("clause_links")
    op.drop_table("ai_models")
