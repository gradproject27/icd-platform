"""Drop the unused incidents.status column; add the incident_current view (BUG-09)

The live incident status is C5's incident_lifecycle.status (migration 0003). incidents.status
was written once as 'new' and never updated or read (audit of 30 Nov 2026, BUG-09). The view
incident_current gives SQL reports one place with the live status ('new' until C5 tracks the
incident, as the API does).

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | Sequence[str] | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Columns listed by name, so a later column added to incidents does not break the view.
INCIDENT_CURRENT = """
CREATE VIEW incident_current AS
SELECT i.incident_id, i.upload_id, COALESCE(l.status, 'new') AS status, i.incident_type,
       i.risk_score, i.risk_level, i.first_event_at, i.last_event_at, i.created_at,
       i.updated_at, i.correlation_config_version, i.data
FROM incidents i
LEFT JOIN incident_lifecycle l ON l.incident_id = i.incident_id
"""


def upgrade() -> None:
    op.drop_column("incidents", "status")
    op.execute(INCIDENT_CURRENT)


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS incident_current")
    op.add_column(
        "incidents",
        sa.Column("status", sa.String(length=32), nullable=False, server_default="new"),
    )
    # Restore the live value, not the stale 'new'.
    op.execute(
        "UPDATE incidents i SET status = l.status FROM incident_lifecycle l "
        "WHERE l.incident_id = i.incident_id"
    )
    op.alter_column("incidents", "status", server_default=None)
