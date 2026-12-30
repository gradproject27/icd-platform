"""Verified weaknesses: who checked one, which attacks use it, when it was repaired, and EPSS

Additive. Nothing stored is verified until a person says so, so no risk changes by this migration.
A repaired one gets the day it was last changed as the day of its repair.

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0019"
down_revision: str | Sequence[str] | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSONB = postgresql.JSONB(astext_type=sa.Text())
COLUMNS = (
    ("epss", sa.Float()),
    ("epss_on", sa.Date()),
    ("evidence", sa.Text()),
    ("verified_by", sa.String(length=64)),
    ("verified_at", sa.DateTime(timezone=True)),
    ("fixed_on", sa.Date()),
)


def upgrade() -> None:
    op.add_column(
        "vulnerabilities",
        sa.Column("attacks", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
    )
    for name, kind in COLUMNS:
        op.add_column("vulnerabilities", sa.Column(name, kind, nullable=True))
    op.execute(
        "UPDATE vulnerabilities SET fixed_on = (updated_at AT TIME ZONE 'UTC')::date "
        "WHERE status = 'fixed'"
    )
    op.create_check_constraint(
        "vulnerabilities_epss", "vulnerabilities", "epss IS NULL OR (epss >= 0 AND epss <= 1)"
    )
    op.create_check_constraint(
        "vulnerabilities_verified",
        "vulnerabilities",
        "(verified_by IS NULL) = (verified_at IS NULL) "
        "AND (verified_by IS NULL OR evidence IS NOT NULL)",
    )
    op.create_check_constraint(
        "vulnerabilities_fixed", "vulnerabilities", "(status = 'fixed') = (fixed_on IS NOT NULL)"
    )


def downgrade() -> None:
    for name in ("vulnerabilities_fixed", "vulnerabilities_verified", "vulnerabilities_epss"):
        op.drop_constraint(name, "vulnerabilities", type_="check")
    for name, _ in reversed(COLUMNS):
        op.drop_column("vulnerabilities", name)
    op.drop_column("vulnerabilities", "attacks")
