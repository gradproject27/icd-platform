"""Hash chain over the audit trail (P0-06)

Records written before this migration are chained in their stored order and marked backfilled:
the chain proves they have not changed since the migration, not before it.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.audit.chain import GENESIS, RECORD_FIELDS, record_hash

revision: str = "0013"
down_revision: str | Sequence[str] | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

REFUSE = """
CREATE FUNCTION audit_trail_refuse() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'TRUNCATE' AND current_setting('icd.allow_reset', true) = '1' THEN
        RETURN NULL;  -- app/demo/reset.py, an empty platform for a demo or a test
    END IF;
    RAISE EXCEPTION '% is append-only: % refused', TG_TABLE_NAME, TG_OP
        USING ERRCODE = 'insufficient_privilege';
END;
$$
"""


def _backfill() -> None:
    connection = op.get_bind()
    chain = sa.table(
        "audit_chain",
        *(sa.column(n) for n in ("position", "seq", "previous_hash", "record_hash", "backfilled")),
    )
    previous, position, batch = GENESIS, 0, []
    names = ", ".join(("seq", *RECORD_FIELDS))
    rows = connection.execute(sa.text(f"SELECT {names} FROM audit_records ORDER BY seq"))
    for row in rows.mappings().all():
        position += 1
        digest = record_hash(position, row["seq"], previous, row)
        batch.append(
            {
                "position": position,
                "seq": row["seq"],
                "previous_hash": previous,
                "record_hash": digest,
                "backfilled": True,
            }
        )
        previous = digest
    if batch:
        connection.execute(sa.insert(chain), batch)


def upgrade() -> None:
    op.create_table(
        "audit_chain",
        sa.Column("position", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("seq", sa.BigInteger(), nullable=False),
        sa.Column("previous_hash", sa.String(length=64), nullable=False),
        sa.Column("record_hash", sa.String(length=64), nullable=False),
        sa.Column("backfilled", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["seq"], ["audit_records.seq"], name="audit_chain_record"),
        sa.PrimaryKeyConstraint("position"),
        sa.UniqueConstraint("seq"),
    )
    op.execute("LOCK TABLE audit_records IN EXCLUSIVE MODE")
    _backfill()
    op.execute(REFUSE)
    op.execute(
        "CREATE TRIGGER audit_chain_append_only BEFORE UPDATE OR DELETE ON audit_chain "
        "FOR EACH ROW EXECUTE FUNCTION audit_trail_refuse()"
    )
    for table in ("audit_chain", "audit_records"):
        op.execute(
            f"CREATE TRIGGER {table}_no_truncate BEFORE TRUNCATE ON {table} "
            "FOR EACH STATEMENT EXECUTE FUNCTION audit_trail_refuse()"
        )


def downgrade() -> None:
    op.execute("DROP TRIGGER audit_records_no_truncate ON audit_records")
    op.drop_table("audit_chain")
    op.execute("DROP FUNCTION audit_trail_refuse()")
