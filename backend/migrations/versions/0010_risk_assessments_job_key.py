"""One risk_assessments row per incident, phase and job; upload FK; effective view (BUG-10)

A job that stored its incidents and then lost its worker is run again with the same job ID;
the unique index (incident_id, phase, job_id) with INSERT ... ON CONFLICT DO NOTHING keeps that
retry from adding a second row. Rows written outside a job, and rows from before this
migration, have job_id NULL and are never blocked (NULLs are distinct). The table stays
append-only (the trigger of 0008 blocks UPDATE and DELETE only), so earlier rows are not
rewritten. The view risk_assessments_effective labels every row so reports can keep only the
current ones (RV1-D17 keeps the others on record).

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | Sequence[str] | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EFFECTIVE = """
CREATE VIEW risk_assessments_effective AS
SELECT r.assessment_id, r.incident_id, r.upload_id, r.phase, r.score, r.level,
       r.config_version, r.computed_at, r.recorded_at, r.job_id, r.attempt, r.data,
       CASE
           WHEN r.job_id IS NULL THEN 'legacy_or_direct'
           WHEN j.state = 'failed' THEN 'discarded_attempt'
           WHEN i.incident_id IS NULL THEN 'incident_replaced'
           ELSE 'current'
       END AS record_state
FROM risk_assessments r
LEFT JOIN jobs j ON j.job_id = r.job_id
LEFT JOIN incidents i ON i.incident_id = r.incident_id
"""


def upgrade() -> None:
    op.add_column("risk_assessments", sa.Column("job_id", sa.String(length=128), nullable=True))
    op.add_column("risk_assessments", sa.Column("attempt", sa.Integer(), nullable=True))
    op.create_index(
        "risk_assessments_once_per_job",
        "risk_assessments",
        ["incident_id", "phase", "job_id"],
        unique=True,
    )
    # Uploads are removed only by the demo reset, which truncates every table.
    op.create_foreign_key(
        "risk_assessments_upload", "risk_assessments", "uploads", ["upload_id"], ["upload_id"]
    )
    op.execute(EFFECTIVE)


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS risk_assessments_effective")
    op.drop_constraint("risk_assessments_upload", "risk_assessments", type_="foreignkey")
    op.drop_index("risk_assessments_once_per_job", table_name="risk_assessments")
    op.drop_column("risk_assessments", "attempt")
    op.drop_column("risk_assessments", "job_id")
