"""The console: views, intelligence, playbooks, teamwork, vulnerabilities, connectors

Additive: new tables, one new kind of job, and four starter playbooks that a manager can change or
switch off. No existing row is touched. Going back drops the new tables with what is in them.

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-29
"""

from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0017"
down_revision: str | Sequence[str] | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


KINDS = "'ingest', 'analysis', 'confidence'"


def playbook(playbook_id: str, name: str, description: str, types: list[str], steps: list[str]):
    """A step that starts with "Decide" leads to the decision page."""
    return {
        "playbook_id": playbook_id,
        "name": name,
        "description": description,
        "applies_to": {"incident_types": types, "min_level": None},
        "steps": [
            {"kind": "decision" if step.startswith("Decide") else "manual", "title": step}
            for step in steps
        ],
        "enabled": True,
        "version": 1,
        "updated_by": "system",
    }


STARTERS = [
    playbook(
        "password-attack",
        "Password attack",
        "Many failed sign-ins, or a sign-in that succeeded after them.",
        ["Brute Force", "Valid Accounts"],
        [
            "Check whether any sign-in succeeded after the failures, and from which address",
            "Ask the owner of the account whether the sign-in was theirs",
            "Look for other accounts that the same address tried",
            "Decide the response on the incident",
            "If the account was taken over: have its password changed and its sessions ended",
            "Write down in the case what was found and why the verdict was chosen",
        ],
    ),
    playbook(
        "web-attack",
        "Attack on a web application",
        "Injection, path traversal, command or secret-file requests against a web server.",
        ["Exploit Public-Facing Application", "Active Scanning"],
        [
            "Check how the server answered: a success with data is more serious than a refusal",
            "Compare the requests with the application's own log for the same minutes",
            "Check whether the server has an open vulnerability that fits",
            "Decide the response on the incident",
            "If a secret file was read: have the secrets in it replaced",
            "Tell the owner of the application what has to be repaired",
        ],
    ),
    playbook(
        "privilege-change",
        "Unexpected account or right",
        "A new account, a new administrator, or a sensitive command with raised rights.",
        ["Create Account", "Account Manipulation", "Abuse Elevation Control Mechanism"],
        [
            "Find the change request or the person who ordered this change",
            "Check what the account did before and after the change",
            "Decide the response on the incident",
            "If nobody ordered it: have the account or right withdrawn and look for others",
        ],
    ),
    playbook(
        "host-compromise",
        "Computer possibly taken over",
        "Stolen credentials from memory, hidden commands, a suspicious service or a cleared log.",
        [
            "OS Credential Dumping",
            "Command and Scripting Interpreter",
            "Create or Modify System Process",
            "Indicator Removal",
        ],
        [
            "Do not switch the computer off: its memory may be evidence",
            "Check which accounts were signed in on it",
            "Look for the same process, service or command on other computers",
            "Decide the response on the incident",
            "Plan the change of every password that was used on it",
            "Start the clock of any duty to report, if personal data may be concerned",
        ],
    ),
]


def upgrade() -> None:
    op.create_table(
        "case_deadlines",
        sa.Column("deadline_id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("incident_id", sa.String(length=128), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("met_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("met_by", sa.String(length=64), nullable=True),
        sa.PrimaryKeyConstraint("deadline_id"),
    )
    op.create_index(
        op.f("ix_case_deadlines_incident_id"), "case_deadlines", ["incident_id"], unique=False
    )
    op.create_table(
        "connectors",
        sa.Column("connector_id", sa.String(length=40), nullable=False),
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("config", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_ok_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("last_error_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failures", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("delivered", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("cursor", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint("(kind = 'push') = (token_hash IS NOT NULL)", name="connectors_token"),
        sa.CheckConstraint("kind IN ('push', 'webhook')", name="connectors_kind"),
        sa.PrimaryKeyConstraint("connector_id"),
        sa.UniqueConstraint("name"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_table(
        "expected_activity",
        sa.Column("entry_id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("rule_id", sa.String(length=128), nullable=True),
        sa.Column("field", sa.String(length=16), nullable=False),
        sa.Column("value", sa.String(length=255), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_by", sa.String(length=64), nullable=True),
        sa.PrimaryKeyConstraint("entry_id"),
    )
    op.create_table(
        "indicators",
        sa.Column("indicator_id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("purpose", sa.String(length=8), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("value", sa.String(length=512), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("source", sa.String(length=120), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("purpose IN ('threat', 'decoy')", name="indicators_purpose"),
        sa.PrimaryKeyConstraint("indicator_id"),
        sa.UniqueConstraint("purpose", "kind", "value", name="indicators_value"),
    )
    op.create_table(
        "playbooks",
        sa.Column("playbook_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("applies_to", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("steps", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("updated_by", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("playbook_id"),
    )
    op.create_table(
        "rule_states",
        sa.Column("rule_id", sa.String(length=128), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("changed_by", sa.String(length=64), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("rule_id"),
    )
    op.create_table(
        "saved_views",
        sa.Column("view_id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("owner", sa.String(length=64), nullable=False),
        sa.Column("page", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("query", sa.Text(), nullable=False),
        sa.Column("shared", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("view_id"),
        sa.UniqueConstraint("owner", "page", "name", name="saved_views_name"),
    )
    op.create_index(op.f("ix_saved_views_page"), "saved_views", ["page"], unique=False)
    op.create_table(
        "shift_handovers",
        sa.Column("handover_id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("author", sa.String(length=64), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("figures", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("handover_id"),
    )
    op.create_table(
        "sla_targets",
        sa.Column("level", sa.String(length=16), nullable=False),
        sa.Column("take_minutes", sa.Integer(), nullable=False),
        sa.Column("decide_minutes", sa.Integer(), nullable=False),
        sa.Column("changed_by", sa.String(length=64), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("take_minutes > 0 AND decide_minutes > 0", name="sla_targets_positive"),
        sa.PrimaryKeyConstraint("level"),
    )
    op.create_table(
        "access_reviews",
        sa.Column("review_id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("username", sa.String(length=64), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("outcome", sa.String(length=8), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("reviewed_by", sa.String(length=64), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["username"],
            ["users.username"],
        ),
        sa.PrimaryKeyConstraint("review_id"),
    )
    op.create_index(
        op.f("ix_access_reviews_username"), "access_reviews", ["username"], unique=False
    )
    op.create_table(
        "playbook_runs",
        sa.Column("run_id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("playbook_id", sa.String(length=64), nullable=False),
        sa.Column("playbook_version", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("incident_id", sa.String(length=128), nullable=False),
        sa.Column("started_by", sa.String(length=64), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["playbook_id"],
            ["playbooks.playbook_id"],
        ),
        sa.PrimaryKeyConstraint("run_id"),
    )
    op.create_index(
        op.f("ix_playbook_runs_incident_id"), "playbook_runs", ["incident_id"], unique=False
    )
    op.create_index(
        op.f("ix_playbook_runs_playbook_id"), "playbook_runs", ["playbook_id"], unique=False
    )
    op.create_table(
        "vulnerabilities",
        sa.Column("vulnerability_id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("asset_id", sa.String(length=128), nullable=False),
        sa.Column("cve", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("cvss", sa.Float(), nullable=True),
        sa.Column("status", sa.String(length=8), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("source", sa.String(length=120), nullable=False),
        sa.Column("found_on", sa.Date(), nullable=False),
        sa.Column("updated_by", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('open', 'accepted', 'fixed')", name="vulnerabilities_status"
        ),
        sa.CheckConstraint(
            "cvss IS NULL OR (cvss >= 0 AND cvss <= 10)", name="vulnerabilities_cvss"
        ),
        sa.ForeignKeyConstraint(
            ["asset_id"],
            ["assets.asset_id"],
        ),
        sa.PrimaryKeyConstraint("vulnerability_id"),
        sa.UniqueConstraint("asset_id", "cve", name="vulnerabilities_once"),
    )
    op.create_index(
        op.f("ix_vulnerabilities_asset_id"), "vulnerabilities", ["asset_id"], unique=False
    )
    op.create_table(
        "case_tasks",
        sa.Column("task_id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("incident_id", sa.String(length=128), nullable=False),
        sa.Column("run_id", sa.BigInteger(), nullable=True),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("state", sa.String(length=8), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_by", sa.String(length=64), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "(state = 'open') = (finished_at IS NULL) AND (state = 'open') = (finished_by IS NULL)",
            name="case_tasks_finished",
        ),
        sa.CheckConstraint("state IN ('open', 'done', 'skipped')", name="case_tasks_state"),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["playbook_runs.run_id"],
        ),
        sa.PrimaryKeyConstraint("task_id"),
    )
    op.create_index(
        "case_tasks_by_incident", "case_tasks", ["incident_id", "task_id"], unique=False
    )
    op.create_table(
        "copilot_turns",
        sa.Column("turn_id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("incident_id", sa.String(length=128), nullable=False),
        sa.Column("job_id", sa.String(length=128), nullable=False),
        sa.Column("asked_by", sa.String(length=64), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("statements", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("problem", sa.Text(), nullable=True),
        sa.Column("model_id", sa.Text(), nullable=True),
        sa.Column("asked_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["jobs.job_id"],
        ),
        sa.PrimaryKeyConstraint("turn_id"),
        sa.UniqueConstraint("job_id"),
    )
    op.create_index(
        op.f("ix_copilot_turns_incident_id"), "copilot_turns", ["incident_id"], unique=False
    )

    for event in ("BEFORE UPDATE OR DELETE", "BEFORE TRUNCATE"):
        row = "UPDATE" in event
        name = "shift_handovers_append_only" if row else "shift_handovers_no_truncate"
        op.execute(
            f"CREATE TRIGGER {name} {event} ON shift_handovers "
            f"FOR EACH {'ROW' if row else 'STATEMENT'} EXECUTE FUNCTION audit_trail_refuse()"
        )
    op.drop_constraint("jobs_kind", "jobs", type_="check")
    op.create_check_constraint("jobs_kind", "jobs", f"kind IN ({KINDS}, 'copilot')")
    table = sa.table(
        "playbooks",
        *(sa.column(name) for name in ("playbook_id", "name", "description")),
        sa.column("applies_to", postgresql.JSONB()),
        sa.column("steps", postgresql.JSONB()),
        *(sa.column(name) for name in ("enabled", "version", "updated_by")),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    now = datetime.now(UTC)
    op.bulk_insert(table, [{**starter, "updated_at": now} for starter in STARTERS])


def downgrade() -> None:
    op.drop_index(op.f("ix_copilot_turns_incident_id"), table_name="copilot_turns")
    op.drop_table("copilot_turns")
    op.execute("DELETE FROM jobs WHERE kind = 'copilot'")
    op.drop_constraint("jobs_kind", "jobs", type_="check")
    op.create_check_constraint("jobs_kind", "jobs", f"kind IN ({KINDS})")
    op.drop_index("case_tasks_by_incident", table_name="case_tasks")
    op.drop_table("case_tasks")
    op.drop_index(op.f("ix_vulnerabilities_asset_id"), table_name="vulnerabilities")
    op.drop_table("vulnerabilities")
    op.drop_index(op.f("ix_playbook_runs_playbook_id"), table_name="playbook_runs")
    op.drop_index(op.f("ix_playbook_runs_incident_id"), table_name="playbook_runs")
    op.drop_table("playbook_runs")
    op.drop_index(op.f("ix_access_reviews_username"), table_name="access_reviews")
    op.drop_table("access_reviews")
    op.drop_table("sla_targets")
    op.drop_table("shift_handovers")
    op.drop_index(op.f("ix_saved_views_page"), table_name="saved_views")
    op.drop_table("saved_views")
    op.drop_table("rule_states")
    op.drop_table("playbooks")
    op.drop_table("indicators")
    op.drop_table("expected_activity")
    op.drop_table("connectors")
    op.drop_index(op.f("ix_case_deadlines_incident_id"), table_name="case_deadlines")
    op.drop_table("case_deadlines")
