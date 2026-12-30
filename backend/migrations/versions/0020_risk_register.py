"""The risk register: risks, their treatments, and acceptance signed by a second person

A weakness that one person had accepted alone is open again, with its reason kept: an acceptance
now needs a second person and an end date, and neither was ever given. No risk changes by it.

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | Sequence[str] | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "risks",
        sa.Column("risk_id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("incident_id", sa.String(length=128), nullable=True),
        sa.Column("vulnerability_id", sa.BigInteger(), nullable=True),
        sa.Column("likelihood", sa.String(length=16), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("owner", sa.String(length=200), nullable=True),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_by", sa.String(length=64), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("close_reason", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "(closed_at IS NULL) = (closed_by IS NULL) "
            "AND (closed_at IS NULL) = (close_reason IS NULL)",
            name="risks_closed",
        ),
        sa.CheckConstraint(
            "(incident_id IS NULL) <> (vulnerability_id IS NULL) "
            "AND (vulnerability_id IS NULL) = (likelihood IS NULL)",
            name="risks_source",
        ),
        sa.ForeignKeyConstraint(
            ["vulnerability_id"],
            ["vulnerabilities.vulnerability_id"],
        ),
        sa.PrimaryKeyConstraint("risk_id"),
    )
    op.create_index(
        "risks_one_per_incident",
        "risks",
        ["incident_id"],
        unique=True,
        postgresql_where=sa.text("closed_at IS NULL"),
    )
    op.create_index(
        "risks_one_per_weakness",
        "risks",
        ["vulnerability_id"],
        unique=True,
        postgresql_where=sa.text("closed_at IS NULL"),
    )
    op.create_table(
        "risk_treatments",
        sa.Column("treatment_id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("risk_id", sa.BigInteger(), nullable=False),
        sa.Column("choice", sa.String(length=8), nullable=False),
        sa.Column("plan", sa.Text(), nullable=False),
        sa.Column("party", sa.String(length=200), nullable=True),
        sa.Column("until", sa.Date(), nullable=False),
        sa.Column("state", sa.String(length=8), nullable=False),
        sa.Column("proposed_by", sa.String(length=64), nullable=False),
        sa.Column("proposed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("signed_by", sa.String(length=64), nullable=True),
        sa.Column("signed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sign_reason", sa.Text(), nullable=True),
        sa.Column("accepted_level", sa.String(length=16), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("end_reason", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "(choice = 'transfer') = (party IS NOT NULL)", name="risk_treatments_party"
        ),
        sa.CheckConstraint(
            "(state = 'ended') = (ended_at IS NOT NULL) "
            "AND (ended_at IS NULL) = (end_reason IS NULL)",
            name="risk_treatments_ended",
        ),
        sa.CheckConstraint(
            "choice <> 'accept' OR state <> 'active' OR "
            "(signed_by IS NOT NULL AND sign_reason IS NOT NULL AND accepted_level IS NOT NULL)",
            name="risk_treatments_signed",
        ),
        sa.CheckConstraint(
            "choice IN ('mitigate', 'transfer', 'avoid', 'accept')", name="risk_treatments_choice"
        ),
        sa.CheckConstraint(
            "state IN ('pending', 'active', 'refused', 'ended')", name="risk_treatments_state"
        ),
        sa.CheckConstraint(
            "(signed_by IS NULL) = (signed_at IS NULL) "
            "AND (signed_by IS NULL) = (sign_reason IS NULL)",
            name="risk_treatments_signature",
        ),
        sa.CheckConstraint(
            "signed_by IS NULL OR signed_by <> proposed_by", name="risk_treatments_second_person"
        ),
        sa.ForeignKeyConstraint(
            ["risk_id"],
            ["risks.risk_id"],
        ),
        sa.PrimaryKeyConstraint("treatment_id"),
    )
    op.create_index(
        op.f("ix_risk_treatments_risk_id"), "risk_treatments", ["risk_id"], unique=False
    )
    op.create_index(
        "risk_treatments_one_active",
        "risk_treatments",
        ["risk_id"],
        unique=True,
        postgresql_where=sa.text("state = 'active'"),
    )
    op.create_index(
        "risk_treatments_one_pending",
        "risk_treatments",
        ["risk_id"],
        unique=True,
        postgresql_where=sa.text("state = 'pending'"),
    )
    op.execute(
        "UPDATE vulnerabilities SET status = 'open', "
        "note = 'Accepted by one person before signatures were needed: ' || coalesce(note, '') "
        "WHERE status = 'accepted'"
    )


def downgrade() -> None:
    op.drop_index(
        "risk_treatments_one_pending",
        table_name="risk_treatments",
        postgresql_where=sa.text("state = 'pending'"),
    )
    op.drop_index(
        "risk_treatments_one_active",
        table_name="risk_treatments",
        postgresql_where=sa.text("state = 'active'"),
    )
    op.drop_index(op.f("ix_risk_treatments_risk_id"), table_name="risk_treatments")
    op.drop_table("risk_treatments")
    op.drop_index(
        "risks_one_per_weakness", table_name="risks", postgresql_where=sa.text("closed_at IS NULL")
    )
    op.drop_index(
        "risks_one_per_incident", table_name="risks", postgresql_where=sa.text("closed_at IS NULL")
    )
    op.drop_table("risks")
