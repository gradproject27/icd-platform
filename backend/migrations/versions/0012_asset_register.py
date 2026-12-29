"""Asset register, and the asset an assessment and a response were about (P0-07, P0-08)

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0012"
down_revision: str | Sequence[str] | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSONB = postgresql.JSONB(astext_type=sa.Text())
TIME = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "assets",
        sa.Column("asset_id", sa.String(length=128), nullable=False),
        sa.Column("owner", sa.Text(), nullable=False),
        sa.Column("business_function", sa.Text(), nullable=False),
        sa.Column("criticality_tier", sa.Integer(), nullable=False),
        sa.Column("environment", sa.String(length=32), nullable=False),
        sa.Column("protected", sa.Boolean(), nullable=False),
        sa.Column("recovery_time_minutes", sa.Integer(), nullable=True),
        sa.Column("recovery_point_minutes", sa.Integer(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", TIME, nullable=False),
        sa.Column("updated_at", TIME, nullable=False),
        sa.Column("updated_by", sa.String(length=128), nullable=False),
        sa.CheckConstraint("criticality_tier BETWEEN 1 AND 4", name="assets_tier"),
        sa.CheckConstraint("version >= 1", name="assets_version"),
        sa.PrimaryKeyConstraint("asset_id"),
    )
    op.create_table(
        "asset_identifiers",
        sa.Column("identifier_id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("asset_id", sa.String(length=128), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("fixed", sa.Boolean(), nullable=False),
        sa.Column("valid_from", TIME, nullable=True),
        sa.Column("valid_to", TIME, nullable=True),
        sa.CheckConstraint("kind IN ('hostname', 'ip')", name="asset_identifiers_kind"),
        sa.CheckConstraint(
            "valid_to IS NULL OR valid_from IS NULL OR valid_to > valid_from",
            name="asset_identifiers_validity",
        ),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.asset_id"]),
        sa.PrimaryKeyConstraint("identifier_id"),
    )
    op.create_index("asset_identifiers_lookup", "asset_identifiers", ["kind", "value"])
    op.create_index(op.f("ix_asset_identifiers_asset_id"), "asset_identifiers", ["asset_id"])
    op.create_table(
        "asset_revisions",
        sa.Column("asset_id", sa.String(length=128), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("changed_by", sa.String(length=128), nullable=False),
        sa.Column("changed_at", TIME, nullable=False),
        sa.Column("data", JSONB, nullable=False),
        sa.PrimaryKeyConstraint("asset_id", "version"),
    )
    op.execute(
        """
        CREATE FUNCTION asset_revisions_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'asset_revisions is append-only: % refused', TG_OP
                USING ERRCODE = 'insufficient_privilege';
        END;
        $$
        """
    )
    op.execute(
        "CREATE TRIGGER asset_revisions_append_only BEFORE UPDATE OR DELETE ON asset_revisions "
        "FOR EACH ROW EXECUTE FUNCTION asset_revisions_append_only()"
    )
    # The assets behind a score, as they were then; later changes to the register do not touch it.
    op.add_column("risk_assessments", sa.Column("assets", JSONB, nullable=True))
    op.add_column("incident_lifecycle", sa.Column("target_asset", JSONB, nullable=True))


def downgrade() -> None:
    op.drop_column("incident_lifecycle", "target_asset")
    op.drop_column("risk_assessments", "assets")
    op.execute("DROP TRIGGER asset_revisions_append_only ON asset_revisions")
    op.execute("DROP FUNCTION asset_revisions_append_only()")
    op.drop_table("asset_revisions")
    op.drop_index(op.f("ix_asset_identifiers_asset_id"), table_name="asset_identifiers")
    op.drop_index("asset_identifiers_lookup", table_name="asset_identifiers")
    op.drop_table("asset_identifiers")
    op.drop_table("assets")
