"""Blind ratings by people.

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0023"
down_revision: str | Sequence[str] | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "rating_rounds",
        sa.Column("round_id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("method", sa.String(length=32), nullable=False),
        sa.Column("state", sa.String(length=16), nullable=False),
        sa.Column("started_by", sa.String(length=64), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_by", sa.String(length=64), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "(state = 'open') = (ended_at IS NULL) AND (ended_at IS NULL) = (ended_by IS NULL)",
            name="rating_rounds_ended",
        ),
        sa.CheckConstraint("state IN ('open', 'closed', 'cancelled')", name="rating_rounds_state"),
        sa.PrimaryKeyConstraint("round_id"),
    )
    op.create_table(
        "rating_items",
        sa.Column("round_id", sa.BigInteger(), nullable=False),
        sa.Column("number", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("incident_id", sa.String(length=128), nullable=False),
        sa.Column("icd_level", sa.String(length=16), nullable=False),
        sa.Column("facts", postgresql.JSONB(), nullable=False),
        sa.ForeignKeyConstraint(["round_id"], ["rating_rounds.round_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("round_id", "number"),
        sa.UniqueConstraint("round_id", "incident_id", name="rating_items_once"),
    )
    op.create_table(
        "ratings",
        sa.Column("round_id", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("number", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("rater", sa.String(length=64), nullable=False),
        sa.Column("level", sa.String(length=16), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("rated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["round_id", "number"],
            ["rating_items.round_id", "rating_items.number"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("round_id", "number", "rater"),
    )


def downgrade() -> None:

    op.drop_table("ratings")
    op.drop_table("rating_items")
    op.drop_table("rating_rounds")
