"""The business profile of assets, its confirmation, and the company behind them

Additive: every asset keeps its values and has no profile until a person enters one.

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0018"
down_revision: str | Sequence[str] | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSONB = postgresql.JSONB(astext_type=sa.Text())


def upgrade() -> None:
    op.add_column("assets", sa.Column("profile", JSONB, nullable=True))
    op.add_column("assets", sa.Column("confirmation", JSONB, nullable=True))
    op.create_table(
        "company",
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("sector", sa.Text(), nullable=False),
        sa.Column("size", sa.String(length=16), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_by", sa.String(length=128), nullable=False),
        sa.CheckConstraint("company_id = 1", name="company_only_one"),
        sa.PrimaryKeyConstraint("company_id"),
    )


def downgrade() -> None:
    op.drop_table("company")
    op.drop_column("assets", "confirmation")
    op.drop_column("assets", "profile")
