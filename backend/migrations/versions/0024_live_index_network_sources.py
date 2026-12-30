"""The live-source indexes also cover the network devices (fortigate, suricata).

`events_live` and `events_live_time` are partial indexes over the live sources: replay protection
and detection across uploads read them. Since #90 the firewall and the IDS are live sources too,
so their events get the same indexes. Only the index predicate changes; no data moves.

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0024"
down_revision: str | Sequence[str] | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BEFORE = "dataset_id IN ('linux-auth', 'web-access', 'windows-events', 'wazuh-alerts')"
AFTER = (
    "dataset_id IN ('linux-auth', 'web-access', 'windows-events', 'wazuh-alerts', "
    "'fortigate', 'suricata')"
)


def _indexes(predicate: str) -> None:
    op.drop_index("events_live_time", table_name="events")
    op.drop_index("events_live", table_name="events")
    op.create_index(
        "events_live", "events", ["dataset_id", "event_id"], postgresql_where=sa.text(predicate)
    )
    op.create_index(
        "events_live_time",
        "events",
        ["dataset_id", "timestamp"],
        postgresql_where=sa.text(predicate),
    )


def upgrade() -> None:
    _indexes(AFTER)


def downgrade() -> None:
    _indexes(BEFORE)
