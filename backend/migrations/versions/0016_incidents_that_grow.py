"""An incident that continues another one (P1)

Additive: two empty columns. Which upload an event of an incident came from was stored already.

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016"
down_revision: str | Sequence[str] | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "incidents", sa.Column("continues_incident_id", sa.String(length=128), nullable=True)
    )
    op.add_column("incidents", sa.Column("continues_reason", sa.String(length=16), nullable=True))
    op.create_foreign_key(
        "incidents_continues_incident_id_fkey",
        "incidents",
        "incidents",
        ["continues_incident_id"],
        ["incident_id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_incidents_continues_incident_id", "incidents", ["continues_incident_id"])
    op.create_check_constraint(
        "incidents_continues_reason", "incidents", "continues_reason IN ('decided', 'size_cap')"
    )


def downgrade() -> None:
    op.drop_constraint("incidents_continues_reason", "incidents")
    op.drop_index("ix_incidents_continues_incident_id", "incidents")
    op.drop_constraint("incidents_continues_incident_id_fkey", "incidents")
    op.drop_column("incidents", "continues_reason")
    op.drop_column("incidents", "continues_incident_id")
