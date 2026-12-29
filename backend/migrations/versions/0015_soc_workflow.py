"""Detection, alerts and case work (contracts 1.6)

An event gets `suspicious`: a rule or source tool found it, or its dataset labels it as an attack.
Stored events keep the meaning that they had: only labelled ones were suspicious.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0015"
down_revision: str | Sequence[str] | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TIME = sa.DateTime(timezone=True)
LIVE = "dataset_id IN ('linux-auth', 'web-access', 'windows-events', 'wazuh-alerts')"
SEVERITIES = "'critical', 'high', 'medium', 'low', 'info'"
VERDICTS = "'true_positive', 'benign_true_positive', 'false_positive'"


def upgrade() -> None:
    op.add_column("uploads", sa.Column("source_host", sa.String(length=255), nullable=True))
    op.add_column(
        "events",
        sa.Column("suspicious", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.execute("UPDATE events SET suspicious = true WHERE label_status = 'flagged'")
    suspicious = sa.text("suspicious")
    op.create_index(
        "events_suspicious", "events", ["upload_id", "event_id"], postgresql_where=suspicious
    )
    for column in ("host", "src_ip", "user"):
        op.create_index(
            f"events_suspicious_{column}", "events", [column], postgresql_where=suspicious
        )
    op.create_index(
        "events_live", "events", ["dataset_id", "event_id"], postgresql_where=sa.text(LIVE)
    )
    op.create_index(
        "events_live_time", "events", ["dataset_id", "timestamp"], postgresql_where=sa.text(LIVE)
    )
    op.create_table(
        "alerts",
        sa.Column("alert_id", sa.String(length=128), nullable=False),
        sa.Column("upload_id", sa.String(length=128), nullable=False),
        sa.Column("incident_id", sa.String(length=128), nullable=True),
        sa.Column("rule_id", sa.String(length=128), nullable=False),
        sa.Column("rule_version", sa.String(length=64), nullable=False),
        sa.Column("rules_config_version", sa.String(length=64), nullable=False),
        sa.Column("rules_sha256", sa.String(length=64), nullable=False),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("attack_type", sa.Text(), nullable=True),
        sa.Column("technique_id", sa.String(length=16), nullable=True),
        sa.Column("entities", postgresql.JSONB(), nullable=False),
        sa.Column("event_count", sa.Integer(), nullable=False),
        sa.Column("first_event_at", TIME, nullable=False),
        sa.Column("last_event_at", TIME, nullable=False),
        sa.Column("created_at", TIME, nullable=False),
        sa.CheckConstraint(f"severity IN ({SEVERITIES})", name="alerts_severity"),
        sa.CheckConstraint("source IN ('icd_rule', 'source_tool')", name="alerts_source"),
        sa.ForeignKeyConstraint(["upload_id"], ["uploads.upload_id"]),
        sa.ForeignKeyConstraint(["incident_id"], ["incidents.incident_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("alert_id"),
    )
    op.create_index("alerts_newest", "alerts", [sa.text("last_event_at DESC"), "alert_id"])
    op.create_index(op.f("ix_alerts_incident_id"), "alerts", ["incident_id"])
    op.create_index(op.f("ix_alerts_upload_id"), "alerts", ["upload_id"])
    op.create_table(
        "alert_events",
        sa.Column("alert_id", sa.String(length=128), nullable=False),
        sa.Column("upload_id", sa.String(length=128), nullable=False),
        sa.Column("event_id", sa.String(length=128), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.CheckConstraint("role IN ('match', 'before')", name="alert_events_role"),
        sa.ForeignKeyConstraint(["alert_id"], ["alerts.alert_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["upload_id", "event_id"],
            ["events.upload_id", "events.event_id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("alert_id", "upload_id", "event_id"),
    )
    op.create_index("alert_events_by_event", "alert_events", ["upload_id", "event_id"])
    op.create_table(
        "incident_cases",
        sa.Column("incident_id", sa.String(length=128), nullable=False),
        sa.Column("assignee", sa.String(length=64), nullable=True),
        sa.Column("assigned_at", TIME, nullable=True),
        sa.Column("verdict", sa.String(length=32), nullable=True),
        sa.Column("verdict_reason", sa.Text(), nullable=True),
        sa.Column("verdict_by", sa.String(length=64), nullable=True),
        sa.Column("verdict_at", TIME, nullable=True),
        sa.Column("updated_at", TIME, nullable=False),
        sa.CheckConstraint(f"verdict IN ({VERDICTS})", name="incident_cases_verdict"),
        sa.CheckConstraint(
            "(verdict IS NULL) = (verdict_by IS NULL) AND (verdict IS NULL) = (verdict_at IS NULL)",
            name="incident_cases_verdict_complete",
        ),
        sa.PrimaryKeyConstraint("incident_id"),
    )
    op.create_index(op.f("ix_incident_cases_assignee"), "incident_cases", ["assignee"])
    op.create_table(
        "case_notes",
        sa.Column("note_id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("incident_id", sa.String(length=128), nullable=False),
        sa.Column("author", sa.String(length=64), nullable=False),
        sa.Column("author_role", sa.String(length=32), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", TIME, nullable=False),
        sa.PrimaryKeyConstraint("note_id"),
    )
    op.create_index("case_notes_by_incident", "case_notes", ["incident_id", "note_id"])
    for event in ("BEFORE UPDATE OR DELETE", "BEFORE TRUNCATE"):
        name = "case_notes_append_only" if "UPDATE" in event else "case_notes_no_truncate"
        each = "ROW" if "UPDATE" in event else "STATEMENT"
        op.execute(
            f"CREATE TRIGGER {name} {event} ON case_notes "
            f"FOR EACH {each} EXECUTE FUNCTION audit_trail_refuse()"
        )


def downgrade() -> None:
    for table in ("case_notes", "incident_cases", "alert_events", "alerts"):
        op.drop_table(table)
    for index in (
        "events_live_time",
        "events_live",
        "events_suspicious_user",
        "events_suspicious_src_ip",
        "events_suspicious_host",
        "events_suspicious",
    ):
        op.drop_index(index, table_name="events")
    op.drop_column("events", "suspicious")
    op.drop_column("uploads", "source_host")
