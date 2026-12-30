"""Tables of the console features (migration 0017). None of them holds evidence and none of them
decides anything. Only a verified weakness is read by the risk (app/assets/weakness.py)."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

Timestamp = DateTime(timezone=True)


def _key() -> Mapped[int]:
    return mapped_column(BigInteger, Identity(), primary_key=True)


class SavedViewRow(Base):
    """The filters of a page under a name. For the person who saved it, or for everyone."""

    __tablename__ = "saved_views"
    __table_args__ = (UniqueConstraint("owner", "page", "name", name="saved_views_name"),)

    view_id: Mapped[int] = _key()
    owner: Mapped[str] = mapped_column(String(64))
    page: Mapped[str] = mapped_column(String(32), index=True)
    name: Mapped[str] = mapped_column(String(80))
    query: Mapped[str] = mapped_column(Text)
    shared: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(Timestamp)


class IndicatorRow(Base):
    """A value to look out for: known bad (threat) or bait of our own (decoy)."""

    __tablename__ = "indicators"
    __table_args__ = (
        UniqueConstraint("purpose", "kind", "value", name="indicators_value"),
        CheckConstraint("purpose IN ('threat', 'decoy')", name="indicators_purpose"),
    )

    indicator_id: Mapped[int] = _key()
    purpose: Mapped[str] = mapped_column(String(8))
    kind: Mapped[str] = mapped_column(String(16))
    value: Mapped[str] = mapped_column(String(512))
    severity: Mapped[str] = mapped_column(String(16))
    source: Mapped[str] = mapped_column(String(120))
    note: Mapped[str | None] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean)
    valid_until: Mapped[datetime | None] = mapped_column(Timestamp)
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(Timestamp)
    updated_at: Mapped[datetime] = mapped_column(Timestamp)


class ExpectedActivityRow(Base):
    """Activity that a person has explained. It marks alerts; it never hides or changes one."""

    __tablename__ = "expected_activity"

    entry_id: Mapped[int] = _key()
    rule_id: Mapped[str | None] = mapped_column(String(128))  # null: any rule
    field: Mapped[str] = mapped_column(String(16))  # host, src_ip or user
    value: Mapped[str] = mapped_column(String(255))
    reason: Mapped[str] = mapped_column(Text)
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(Timestamp)
    expires_at: Mapped[datetime] = mapped_column(Timestamp)
    ended_at: Mapped[datetime | None] = mapped_column(Timestamp)
    ended_by: Mapped[str | None] = mapped_column(String(64))


class RuleStateRow(Base):
    """A rule that a manager has switched off or on. No row: on, as shipped."""

    __tablename__ = "rule_states"

    rule_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean)
    reason: Mapped[str] = mapped_column(Text)
    changed_by: Mapped[str] = mapped_column(String(64))
    changed_at: Mapped[datetime] = mapped_column(Timestamp)


class SlaTargetRow(Base):
    """The team's own targets, in minutes. No row: the defaults of app/soc/metrics.py."""

    __tablename__ = "sla_targets"
    __table_args__ = (
        CheckConstraint("take_minutes > 0 AND decide_minutes > 0", name="sla_targets_positive"),
        CheckConstraint(
            "detect_minutes > 0 AND contain_minutes > 0 AND recover_minutes > 0",
            name="sla_targets_response",
        ),
    )

    level: Mapped[str] = mapped_column(String(16), primary_key=True)
    take_minutes: Mapped[int] = mapped_column(Integer)
    decide_minutes: Mapped[int] = mapped_column(Integer)
    # Null: ICD's default (M12-04).
    detect_minutes: Mapped[int | None] = mapped_column(Integer)
    contain_minutes: Mapped[int | None] = mapped_column(Integer)
    recover_minutes: Mapped[int | None] = mapped_column(Integer)
    changed_by: Mapped[str] = mapped_column(String(64))
    changed_at: Mapped[datetime] = mapped_column(Timestamp)


class PlaybookRow(Base):
    __tablename__ = "playbooks"

    playbook_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text)
    applies_to: Mapped[dict[str, Any]] = mapped_column(JSONB)
    steps: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    enabled: Mapped[bool] = mapped_column(Boolean)
    version: Mapped[int] = mapped_column(Integer)
    updated_by: Mapped[str] = mapped_column(String(64))
    updated_at: Mapped[datetime] = mapped_column(Timestamp)


class PlaybookRunRow(Base):
    """A playbook started on an incident. Its steps are the case tasks with this run_id."""

    __tablename__ = "playbook_runs"

    run_id: Mapped[int] = _key()
    playbook_id: Mapped[str] = mapped_column(ForeignKey("playbooks.playbook_id"), index=True)
    playbook_version: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(120))  # as it was called then
    incident_id: Mapped[str] = mapped_column(String(128), index=True)
    started_by: Mapped[str] = mapped_column(String(64))
    started_at: Mapped[datetime] = mapped_column(Timestamp)


class CaseTaskRow(Base):
    __tablename__ = "case_tasks"
    __table_args__ = (
        Index("case_tasks_by_incident", "incident_id", "task_id"),
        CheckConstraint("state IN ('open', 'done', 'skipped')", name="case_tasks_state"),
        CheckConstraint(
            "(state = 'open') = (finished_at IS NULL) AND (state = 'open') = (finished_by IS NULL)",
            name="case_tasks_finished",
        ),
    )

    task_id: Mapped[int] = _key()
    incident_id: Mapped[str] = mapped_column(String(128))
    run_id: Mapped[int | None] = mapped_column(ForeignKey("playbook_runs.run_id"))
    kind: Mapped[str] = mapped_column(String(16))  # manual, or decision: done on the decision page
    title: Mapped[str] = mapped_column(String(300))
    state: Mapped[str] = mapped_column(String(8))
    note: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(Timestamp)
    finished_by: Mapped[str | None] = mapped_column(String(64))
    finished_at: Mapped[datetime | None] = mapped_column(Timestamp)


class CaseDeadlineRow(Base):
    """A duty to report, for example to a data protection authority, with its clock."""

    __tablename__ = "case_deadlines"
    __table_args__ = (
        Index("case_deadlines_one_per_duty", "incident_id", "duty", unique=True,
              postgresql_where=text("duty IS NOT NULL")),
    )  # fmt: skip

    deadline_id: Mapped[int] = _key()
    incident_id: Mapped[str] = mapped_column(String(128), index=True)
    name: Mapped[str] = mapped_column(String(200))
    starts_at: Mapped[datetime] = mapped_column(Timestamp)
    due_at: Mapped[datetime] = mapped_column(Timestamp)
    created_by: Mapped[str] = mapped_column(String(64))
    met_at: Mapped[datetime | None] = mapped_column(Timestamp)
    met_by: Mapped[str | None] = mapped_column(String(64))
    # The duty of a law that a confirmed breach started (app/soc/breach.py); null: set by a person.
    duty: Mapped[str | None] = mapped_column(String(32))


class BreachRow(Base):
    """A person confirmed that personal data was exposed (M12-03). ICD never does it by itself."""

    __tablename__ = "breaches"
    __table_args__ = (
        CheckConstraint("aware_at <= confirmed_at", name="breaches_aware_first"),
        CheckConstraint(
            "(withdrawn_at IS NULL) = (withdrawn_by IS NULL) "
            "AND (withdrawn_at IS NULL) = (withdraw_reason IS NULL)",
            name="breaches_withdrawn",
        ),
        Index("breaches_one_per_incident", "incident_id", unique=True,
              postgresql_where=text("withdrawn_at IS NULL")),
    )  # fmt: skip

    breach_id: Mapped[int] = _key()
    incident_id: Mapped[str] = mapped_column(String(128), index=True)
    what: Mapped[str] = mapped_column(Text)
    laws: Mapped[list[str]] = mapped_column(JSONB)
    people: Mapped[int | None] = mapped_column(Integer)  # null: not known yet
    high_risk: Mapped[bool] = mapped_column(Boolean)
    aware_at: Mapped[datetime] = mapped_column(Timestamp)
    confirmed_by: Mapped[str] = mapped_column(String(64))
    confirmed_at: Mapped[datetime] = mapped_column(Timestamp)
    withdrawn_by: Mapped[str | None] = mapped_column(String(64))
    withdrawn_at: Mapped[datetime | None] = mapped_column(Timestamp)
    withdraw_reason: Mapped[str | None] = mapped_column(Text)


class CsirtRoleRow(Base):
    """Who holds a role of the incident response team. The roles are fixed in app/soc/breach.py."""

    __tablename__ = "csirt_roles"

    role: Mapped[str] = mapped_column(String(32), primary_key=True)
    person: Mapped[str] = mapped_column(String(120))
    deputy: Mapped[str | None] = mapped_column(String(120))
    contact: Mapped[str] = mapped_column(String(300))
    changed_by: Mapped[str] = mapped_column(String(64))
    changed_at: Mapped[datetime] = mapped_column(Timestamp)


class IncidentReviewRow(Base):
    """What people wrote after an incident (M12-04). The figures are never stored: they are worked
    out from the incident at every read, except in the copy that was approved."""

    __tablename__ = "incident_reviews"
    __table_args__ = (
        CheckConstraint("approved_by IS NULL OR approved_by <> written_by", name="reviews_second"),
        CheckConstraint(
            "(approved_by IS NULL) = (approved_at IS NULL) "
            "AND (approved_by IS NULL) = (approved_copy IS NULL)",
            name="reviews_approved",
        ),
    )

    incident_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    root_cause: Mapped[str] = mapped_column(Text)
    lessons: Mapped[str] = mapped_column(Text)
    actions: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    exercise_run_id: Mapped[str | None] = mapped_column(String(128))
    version: Mapped[int] = mapped_column(Integer)
    written_by: Mapped[str] = mapped_column(String(64))
    written_at: Mapped[datetime] = mapped_column(Timestamp)
    approved_by: Mapped[str | None] = mapped_column(String(64))
    approved_at: Mapped[datetime | None] = mapped_column(Timestamp)
    approved_copy: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))


class ShiftHandoverRow(Base):
    """Append-only: UPDATE and DELETE are refused by a trigger, like a case note."""

    __tablename__ = "shift_handovers"

    handover_id: Mapped[int] = _key()
    author: Mapped[str] = mapped_column(String(64))
    starts_at: Mapped[datetime] = mapped_column(Timestamp)
    ends_at: Mapped[datetime] = mapped_column(Timestamp)
    summary: Mapped[str] = mapped_column(Text)
    figures: Mapped[dict[str, Any]] = mapped_column(JSONB)  # counted when it was written
    created_at: Mapped[datetime] = mapped_column(Timestamp)


class VulnerabilityRow(Base):
    __tablename__ = "vulnerabilities"
    __table_args__ = (
        UniqueConstraint("asset_id", "cve", name="vulnerabilities_once"),
        CheckConstraint("status IN ('open', 'accepted', 'fixed')", name="vulnerabilities_status"),
        CheckConstraint("cvss IS NULL OR (cvss >= 0 AND cvss <= 10)", name="vulnerabilities_cvss"),
        CheckConstraint("epss IS NULL OR (epss >= 0 AND epss <= 1)", name="vulnerabilities_epss"),
        CheckConstraint(
            "(verified_by IS NULL) = (verified_at IS NULL) "
            "AND (verified_by IS NULL OR evidence IS NOT NULL)",
            name="vulnerabilities_verified",
        ),
        CheckConstraint(
            "(status = 'fixed') = (fixed_on IS NOT NULL)", name="vulnerabilities_fixed"
        ),
    )

    vulnerability_id: Mapped[int] = _key()
    asset_id: Mapped[str] = mapped_column(ForeignKey("assets.asset_id"), index=True)
    cve: Mapped[str] = mapped_column(String(32))  # or a CWE ID, for the company's own code
    title: Mapped[str] = mapped_column(String(300))
    severity: Mapped[str] = mapped_column(String(16))
    cvss: Mapped[float | None] = mapped_column(Float)
    epss: Mapped[float | None] = mapped_column(Float)  # 0 to 1; changes daily, so with its day
    epss_on: Mapped[date | None] = mapped_column(Date)
    attacks: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    evidence: Mapped[str | None] = mapped_column(Text)
    verified_by: Mapped[str | None] = mapped_column(String(64))
    verified_at: Mapped[datetime | None] = mapped_column(Timestamp)
    fixed_on: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(8))
    note: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(120))
    found_on: Mapped[date] = mapped_column(Date)
    updated_by: Mapped[str] = mapped_column(String(64))
    updated_at: Mapped[datetime] = mapped_column(Timestamp)


class RiskRow(Base):
    """One entry of the risk register (migration 0020). Its level is read from the incident, or
    rated from the asset, at every read; only what people decided is stored."""

    __tablename__ = "risks"
    __table_args__ = (
        CheckConstraint(
            "(incident_id IS NULL) <> (vulnerability_id IS NULL) "
            "AND (vulnerability_id IS NULL) = (likelihood IS NULL)",
            name="risks_source",
        ),
        CheckConstraint(
            "(closed_at IS NULL) = (closed_by IS NULL) "
            "AND (closed_at IS NULL) = (close_reason IS NULL)",
            name="risks_closed",
        ),
        # At most one open entry for the same incident or weakness.
        Index("risks_one_per_incident", "incident_id", unique=True,
              postgresql_where=text("closed_at IS NULL")),
        Index("risks_one_per_weakness", "vulnerability_id", unique=True,
              postgresql_where=text("closed_at IS NULL")),
    )  # fmt: skip

    risk_id: Mapped[int] = _key()
    incident_id: Mapped[str | None] = mapped_column(String(128))
    vulnerability_id: Mapped[int | None] = mapped_column(
        ForeignKey("vulnerabilities.vulnerability_id")
    )
    likelihood: Mapped[str | None] = mapped_column(String(16))  # a person's, for a weakness only
    description: Mapped[str] = mapped_column(Text)
    owner: Mapped[str | None] = mapped_column(String(200))
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(Timestamp)
    closed_by: Mapped[str | None] = mapped_column(String(64))
    closed_at: Mapped[datetime | None] = mapped_column(Timestamp)
    close_reason: Mapped[str | None] = mapped_column(Text)


class RiskTreatmentRow(Base):
    """What was decided about a risk. A new decision ends the old one; nothing is deleted."""

    __tablename__ = "risk_treatments"
    __table_args__ = (
        CheckConstraint(
            "choice IN ('mitigate', 'transfer', 'avoid', 'accept')", name="risk_treatments_choice"
        ),
        CheckConstraint(
            "state IN ('pending', 'active', 'refused', 'ended')", name="risk_treatments_state"
        ),
        CheckConstraint(
            "(choice = 'transfer') = (party IS NOT NULL)", name="risk_treatments_party"
        ),
        # An acceptance counts only with a second person, a written reason and an end date.
        CheckConstraint(
            "choice <> 'accept' OR state <> 'active' OR "
            "(signed_by IS NOT NULL AND sign_reason IS NOT NULL AND accepted_level IS NOT NULL)",
            name="risk_treatments_signed",
        ),
        CheckConstraint(
            "signed_by IS NULL OR signed_by <> proposed_by", name="risk_treatments_second_person"
        ),
        CheckConstraint(
            "(signed_by IS NULL) = (signed_at IS NULL) "
            "AND (signed_by IS NULL) = (sign_reason IS NULL)",
            name="risk_treatments_signature",
        ),
        CheckConstraint(
            "(state = 'ended') = (ended_at IS NOT NULL) "
            "AND (ended_at IS NULL) = (end_reason IS NULL)",
            name="risk_treatments_ended",
        ),
        Index("risk_treatments_one_active", "risk_id", unique=True,
              postgresql_where=text("state = 'active'")),
        Index("risk_treatments_one_pending", "risk_id", unique=True,
              postgresql_where=text("state = 'pending'")),
    )  # fmt: skip

    treatment_id: Mapped[int] = _key()
    risk_id: Mapped[int] = mapped_column(ForeignKey("risks.risk_id"), index=True)
    choice: Mapped[str] = mapped_column(String(8))
    plan: Mapped[str] = mapped_column(Text)
    party: Mapped[str | None] = mapped_column(String(200))  # who takes a transferred risk
    # Mitigate, transfer, avoid: done by this day. Accept: the last day it holds.
    until: Mapped[date] = mapped_column(Date)
    state: Mapped[str] = mapped_column(String(8))
    proposed_by: Mapped[str] = mapped_column(String(64))
    proposed_at: Mapped[datetime] = mapped_column(Timestamp)
    signed_by: Mapped[str | None] = mapped_column(String(64))  # also who refused it
    signed_at: Mapped[datetime | None] = mapped_column(Timestamp)
    sign_reason: Mapped[str | None] = mapped_column(Text)
    accepted_level: Mapped[str | None] = mapped_column(String(16))
    ended_at: Mapped[datetime | None] = mapped_column(Timestamp)
    end_reason: Mapped[str | None] = mapped_column(Text)


class ConnectorRow(Base):
    """A way in for logs (push) or out for messages (webhook)."""

    __tablename__ = "connectors"
    __table_args__ = (
        CheckConstraint("kind IN ('push', 'webhook')", name="connectors_kind"),
        CheckConstraint("(kind = 'push') = (token_hash IS NOT NULL)", name="connectors_token"),
    )

    connector_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    kind: Mapped[str] = mapped_column(String(8))
    name: Mapped[str] = mapped_column(String(120), unique=True)
    config: Mapped[dict[str, Any]] = mapped_column(JSONB)
    token_hash: Mapped[str | None] = mapped_column(String(64), unique=True)  # never the token
    enabled: Mapped[bool] = mapped_column(Boolean)
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(Timestamp)
    last_ok_at: Mapped[datetime | None] = mapped_column(Timestamp)
    last_error: Mapped[str | None] = mapped_column(Text)
    last_error_at: Mapped[datetime | None] = mapped_column(Timestamp)
    failures: Mapped[int] = mapped_column(Integer, server_default=text("0"))  # in a row
    delivered: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    cursor: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))  # audit seq sent


class AccessReviewRow(Base):
    __tablename__ = "access_reviews"

    review_id: Mapped[int] = _key()
    username: Mapped[str] = mapped_column(ForeignKey("users.username"), index=True)
    role: Mapped[str] = mapped_column(String(32))  # what was reviewed
    outcome: Mapped[str] = mapped_column(String(8))  # keep or change
    note: Mapped[str | None] = mapped_column(Text)
    reviewed_by: Mapped[str] = mapped_column(String(64))
    reviewed_at: Mapped[datetime] = mapped_column(Timestamp)


class CopilotTurnRow(Base):
    """A question about an incident and the checked answer, or why there is none."""

    __tablename__ = "copilot_turns"

    turn_id: Mapped[int] = _key()
    incident_id: Mapped[str] = mapped_column(String(128), index=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.job_id"), unique=True)
    asked_by: Mapped[str] = mapped_column(String(64))
    question: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16))  # waiting, answered, refused, failed
    statements: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    problem: Mapped[str | None] = mapped_column(Text)
    model_id: Mapped[str | None] = mapped_column(Text)
    asked_at: Mapped[datetime] = mapped_column(Timestamp)


class RatingRoundRow(Base):
    """A blind rating of stored incidents by people (migration 0023)."""

    __tablename__ = "rating_rounds"
    __table_args__ = (
        CheckConstraint("state IN ('open', 'closed', 'cancelled')", name="rating_rounds_state"),
        CheckConstraint(
            "(state = 'open') = (ended_at IS NULL) AND (ended_at IS NULL) = (ended_by IS NULL)",
            name="rating_rounds_ended",
        ),
    )

    round_id: Mapped[int] = _key()
    title: Mapped[str] = mapped_column(String(300))
    method: Mapped[str] = mapped_column(String(32))
    state: Mapped[str] = mapped_column(String(16))
    started_by: Mapped[str] = mapped_column(String(64))
    started_at: Mapped[datetime] = mapped_column(Timestamp)
    ended_by: Mapped[str | None] = mapped_column(String(64))
    ended_at: Mapped[datetime | None] = mapped_column(Timestamp)


class RatingItemRow(Base):
    """One incident of a round as it was at the start. No foreign key to the incident: the copy
    stays when a retention rule deletes the incident."""

    __tablename__ = "rating_items"
    __table_args__ = (UniqueConstraint("round_id", "incident_id", name="rating_items_once"),)

    round_id: Mapped[int] = mapped_column(
        ForeignKey("rating_rounds.round_id", ondelete="CASCADE"), primary_key=True
    )
    number: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    incident_id: Mapped[str] = mapped_column(String(128))
    icd_level: Mapped[str] = mapped_column(String(16))
    facts: Mapped[dict[str, Any]] = mapped_column(JSONB)


class RatingRow(Base):
    __tablename__ = "ratings"
    __table_args__ = (
        ForeignKeyConstraint(
            ["round_id", "number"],
            ["rating_items.round_id", "rating_items.number"],
            ondelete="CASCADE",
        ),
    )

    round_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    number: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    rater: Mapped[str] = mapped_column(String(64), primary_key=True)
    level: Mapped[str] = mapped_column(String(16))
    note: Mapped[str | None] = mapped_column(Text)
    rated_at: Mapped[datetime] = mapped_column(Timestamp)
