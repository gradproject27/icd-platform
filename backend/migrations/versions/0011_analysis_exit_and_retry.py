"""Confidence basis of a report, the wait before a job retry, and the lookups of failed analysis
jobs (P0-01, P0-02, P0-04)

Numbers 0009 and 0010 are used by the open pull request 76. When it merges first, set
down_revision here to "0010".

Revision ID: 0011
Revises: 0008
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011"
down_revision: str | Sequence[str] | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "analysis_reports",
        sa.Column("confidence_basis", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column("jobs", sa.Column("not_before", sa.DateTime(timezone=True), nullable=True))
    # Every worker poll asks which incidents wait for an analysis that already failed.
    op.execute(
        "CREATE INDEX jobs_analysis_incident ON jobs ((payload ->> 'incident_id'), state) "
        "WHERE kind = 'analysis'"
    )


def downgrade() -> None:
    op.execute("DROP INDEX jobs_analysis_incident")
    op.drop_column("jobs", "not_before")
    op.drop_column("analysis_reports", "confidence_basis")
