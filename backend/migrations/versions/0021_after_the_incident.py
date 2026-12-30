"""After an incident: confirmed breaches, the response team, reviews, and three more targets

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0021"
down_revision: str | Sequence[str] | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "breaches",
        sa.Column("breach_id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("incident_id", sa.String(length=128), nullable=False),
        sa.Column("what", sa.Text(), nullable=False),
        sa.Column("laws", postgresql.JSONB(), nullable=False),
        sa.Column("people", sa.Integer(), nullable=True),
        sa.Column("high_risk", sa.Boolean(), nullable=False),
        sa.Column("aware_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confirmed_by", sa.String(length=64), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("withdrawn_by", sa.String(length=64), nullable=True),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("withdraw_reason", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "(withdrawn_at IS NULL) = (withdrawn_by IS NULL) "
            "AND (withdrawn_at IS NULL) = (withdraw_reason IS NULL)",
            name="breaches_withdrawn",
        ),
        sa.CheckConstraint("aware_at <= confirmed_at", name="breaches_aware_first"),
        sa.PrimaryKeyConstraint("breach_id"),
    )
    op.create_index(
        "breaches_one_per_incident",
        "breaches",
        ["incident_id"],
        unique=True,
        postgresql_where=sa.text("withdrawn_at IS NULL"),
    )
    op.create_index(op.f("ix_breaches_incident_id"), "breaches", ["incident_id"], unique=False)
    op.create_table(
        "csirt_roles",
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("person", sa.String(length=120), nullable=False),
        sa.Column("deputy", sa.String(length=120), nullable=True),
        sa.Column("contact", sa.String(length=300), nullable=False),
        sa.Column("changed_by", sa.String(length=64), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("role"),
    )
    op.create_table(
        "incident_reviews",
        sa.Column("incident_id", sa.String(length=128), nullable=False),
        sa.Column("root_cause", sa.Text(), nullable=False),
        sa.Column("lessons", sa.Text(), nullable=False),
        sa.Column("actions", postgresql.JSONB(), nullable=False),
        sa.Column("exercise_run_id", sa.String(length=128), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("written_by", sa.String(length=64), nullable=False),
        sa.Column("written_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_by", sa.String(length=64), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_copy", postgresql.JSONB(), nullable=True),
        sa.CheckConstraint(
            "(approved_by IS NULL) = (approved_at IS NULL) "
            "AND (approved_by IS NULL) = (approved_copy IS NULL)",
            name="reviews_approved",
        ),
        sa.CheckConstraint(
            "approved_by IS NULL OR approved_by <> written_by", name="reviews_second"
        ),
        sa.PrimaryKeyConstraint("incident_id"),
    )
    op.add_column("case_deadlines", sa.Column("duty", sa.String(length=32), nullable=True))
    op.create_index(
        "case_deadlines_one_per_duty",
        "case_deadlines",
        ["incident_id", "duty"],
        unique=True,
        postgresql_where=sa.text("duty IS NOT NULL"),
    )
    op.add_column("sla_targets", sa.Column("detect_minutes", sa.Integer(), nullable=True))
    op.add_column("sla_targets", sa.Column("contain_minutes", sa.Integer(), nullable=True))
    op.add_column("sla_targets", sa.Column("recover_minutes", sa.Integer(), nullable=True))
    op.create_check_constraint(
        "sla_targets_response",
        "sla_targets",
        "detect_minutes > 0 AND contain_minutes > 0 AND recover_minutes > 0",
    )


def downgrade() -> None:
    op.drop_constraint("sla_targets_response", "sla_targets", type_="check")
    op.drop_column("sla_targets", "recover_minutes")
    op.drop_column("sla_targets", "contain_minutes")
    op.drop_column("sla_targets", "detect_minutes")
    op.drop_index(
        "case_deadlines_one_per_duty",
        table_name="case_deadlines",
        postgresql_where=sa.text("duty IS NOT NULL"),
    )
    op.drop_column("case_deadlines", "duty")
    op.drop_table("incident_reviews")
    op.drop_table("csirt_roles")
    op.drop_index(op.f("ix_breaches_incident_id"), table_name="breaches")
    op.drop_index(
        "breaches_one_per_incident",
        table_name="breaches",
        postgresql_where=sa.text("withdrawn_at IS NULL"),
    )
    op.drop_table("breaches")
