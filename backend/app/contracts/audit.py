"""AuditRecord: a security-relevant decision or action (FR-35, C-14, NFR-S-04, NFR-SF-07).

Records are append-only, so the model is immutable like every contract.
"""

from enum import StrEnum
from typing import Literal, Self

from pydantic import Field, model_validator

from app.contracts.common import Id, JsonScalar, NonEmptyStr, UtcDatetime, _Contract


class AuditEventType(StrEnum):
    """Audit event types (response spec section 11, auth doc; incident.* proposed by C3)."""

    STATUS_CHANGED = "status_changed"
    TRANSITION_REFUSED = "transition_refused"
    ANALYSIS_FAILED = "analysis.failed"
    RESPONSE_WINDOW_OPENED = "response_window.opened"
    RESPONSE_WINDOW_REMINDER = "response_window.reminder"
    DECISION_RECORDED = "decision.recorded"
    DECISION_REFUSED = "decision.refused"
    RESPONSE_WINDOW_EXPIRED = "response_window.expired"
    EXPIRY_DUPLICATE_IGNORED = "expiry_duplicate_ignored"
    SCENARIO_SELECTED = "scenario.selected"
    SCENARIO_NO_MATCH = "scenario.no_match"
    ACTION_SIMULATED = "action.simulated"
    ISOLATION_RELEASED = "isolation.released"
    NOTIFICATION_SENT = "notification.sent"
    AUTH_LOGIN_SUCCEEDED = "auth.login_succeeded"
    AUTH_LOGIN_FAILED = "auth.login_failed"
    AUTH_LOGOUT = "auth.logout"
    AUTH_LOCKOUT = "auth.lockout"
    ACCESS_REFUSED = "access.refused"
    INCIDENT_CREATED = "incident.created"
    INCIDENT_UPDATED = "incident.updated"
    # contracts 1.5, additive (P0-03, P0-07, P0-08)
    RESPONSE_SAFETY_ESCALATED = "response.safety_escalated"
    ASSET_CREATED = "asset.created"
    ASSET_UPDATED = "asset.updated"
    ASSET_IMPORTED = "asset.imported"
    USER_CREATED = "user.created"
    USER_UPDATED = "user.updated"
    DATASET_UPLOADED = "dataset.uploaded"
    ANALYSIS_REQUESTED = "analysis.requested"
    RAW_RECORD_VIEWED = "raw_record.viewed"
    # contracts 1.6, additive (case work, incident reports)
    CASE_ASSIGNED = "case.assigned"
    CASE_NOTE_ADDED = "case.note_added"
    CASE_VERDICT_RECORDED = "case.verdict_recorded"
    INCIDENT_REPORT_EXPORTED = "incident.report_exported"
    # contracts 1.7, additive (the console: detection, intelligence, teamwork, administration)
    DETECTION_RULE_SWITCHED = "detection.rule_switched"
    EXPECTED_ACTIVITY_ADDED = "expected_activity.added"
    EXPECTED_ACTIVITY_ENDED = "expected_activity.ended"
    INDICATOR_CREATED = "indicator.created"
    INDICATOR_UPDATED = "indicator.updated"
    INDICATORS_IMPORTED = "indicator.imported"
    VULNERABILITY_CHANGED = "vulnerability.changed"
    VULNERABILITIES_IMPORTED = "vulnerability.imported"
    CASE_TASK_ADDED = "case.task_added"
    CASE_TASK_CHANGED = "case.task_changed"
    CASE_DEADLINE_CHANGED = "case.deadline_changed"
    PLAYBOOK_CHANGED = "playbook.changed"
    PLAYBOOK_STARTED = "playbook.started"
    SHIFT_HANDED_OVER = "shift.handed_over"
    SLA_TARGETS_CHANGED = "sla.targets_changed"
    CONNECTOR_CHANGED = "connector.changed"
    ACCESS_REVIEWED = "access.reviewed"
    COPILOT_ASKED = "copilot.asked"
    # contracts 1.8, additive (the business profile)
    ASSET_RATING_CONFIRMED = "asset.rating_confirmed"
    COMPANY_CHANGED = "company.changed"
    # contracts 1.11, additive (the risk register)
    RISK_REGISTERED = "risk.registered"
    RISK_TREATMENT_CHOSEN = "risk.treatment_chosen"
    RISK_ACCEPTANCE_DECIDED = "risk.acceptance_decided"
    RISK_ACCEPTANCE_ENDED = "risk.acceptance_ended"
    RISK_CLOSED = "risk.closed"
    # contracts 1.12, additive (after the incident: breach, response team, review)
    BREACH_CONFIRMED = "breach.confirmed"
    BREACH_WITHDRAWN = "breach.withdrawn"
    CSIRT_CHANGED = "csirt.changed"
    REVIEW_WRITTEN = "review.written"
    REVIEW_APPROVED = "review.approved"
    # contracts 1.13, additive (governance: laws, policies, AI models, budget)
    GOVERNANCE_LINK_ADDED = "governance.link_added"
    GOVERNANCE_MAPPING_PROPOSED = "governance.mapping_proposed"
    GOVERNANCE_MAPPING_DECIDED = "governance.mapping_decided"
    GOVERNANCE_REGULATION_ADDED = "governance.regulation_added"
    GOVERNANCE_CLAUSES_REVIEWED = "governance.clauses_reviewed"
    GOVERNANCE_POLICY_CHANGED = "governance.policy_changed"
    GOVERNANCE_POLICY_APPROVED = "governance.policy_approved"
    GOVERNANCE_MODEL_DESCRIBED = "governance.model_described"
    GOVERNANCE_MODEL_APPROVED = "governance.model_approved"
    GOVERNANCE_OPTION_CHANGED = "governance.option_changed"
    # contracts 1.14, additive (blind ratings by people)
    RATING_ROUND_STARTED = "rating.round_started"
    RATING_GIVEN = "rating.given"
    RATING_ROUND_ENDED = "rating.round_ended"


SIMULATED_EVENT_TYPES = frozenset(
    {AuditEventType.ACTION_SIMULATED, AuditEventType.ISOLATION_RELEASED}
)
INCIDENT_SCOPED_EVENT_TYPES = frozenset(
    {
        AuditEventType.STATUS_CHANGED,
        AuditEventType.TRANSITION_REFUSED,
        AuditEventType.ANALYSIS_FAILED,
        AuditEventType.RESPONSE_WINDOW_OPENED,
        AuditEventType.RESPONSE_WINDOW_REMINDER,
        AuditEventType.RESPONSE_WINDOW_EXPIRED,
        AuditEventType.DECISION_RECORDED,
        AuditEventType.DECISION_REFUSED,
        AuditEventType.EXPIRY_DUPLICATE_IGNORED,
        AuditEventType.SCENARIO_SELECTED,
        AuditEventType.SCENARIO_NO_MATCH,
        AuditEventType.ACTION_SIMULATED,
        AuditEventType.ISOLATION_RELEASED,
        AuditEventType.INCIDENT_CREATED,
        AuditEventType.INCIDENT_UPDATED,
        AuditEventType.RESPONSE_SAFETY_ESCALATED,
        AuditEventType.ANALYSIS_REQUESTED,
        AuditEventType.CASE_ASSIGNED,
        AuditEventType.CASE_NOTE_ADDED,
        AuditEventType.CASE_VERDICT_RECORDED,
        AuditEventType.INCIDENT_REPORT_EXPORTED,
        AuditEventType.CASE_TASK_ADDED,
        AuditEventType.CASE_TASK_CHANGED,
        AuditEventType.CASE_DEADLINE_CHANGED,
        AuditEventType.PLAYBOOK_STARTED,
        AuditEventType.COPILOT_ASKED,
        AuditEventType.BREACH_CONFIRMED,
        AuditEventType.BREACH_WITHDRAWN,
        AuditEventType.REVIEW_WRITTEN,
        AuditEventType.REVIEW_APPROVED,
    }
)
NON_USER_ACTORS = frozenset({"system", "anonymous"})


class UserRole(StrEnum):
    """The five roles (P0-03). The first three stored values keep their older names, because
    audit records are never rewritten; security_engineer is only read from old records and
    cannot be given to an account any more."""

    SOC_ANALYST = "soc_analyst"  # Security Analyst
    SOC_MANAGER = "soc_manager"  # Security Manager
    SYSTEM_ADMINISTRATOR = "system_administrator"  # Platform Administrator
    RISK_OWNER = "risk_owner"  # contracts 1.5
    AUDITOR = "auditor"  # contracts 1.5
    SECURITY_ENGINEER = "security_engineer"  # retired


class AuditResult(StrEnum):
    """Outcome of the audited operation."""

    SUCCESS = "success"
    FAILURE = "failure"
    REFUSED = "refused"
    IGNORED = "ignored"


class AuditRecord(_Contract):
    """A record of a security-relevant decision or action (FR-35, C-14, NFR-SF-07)."""

    schema_version: Literal["1.0"] = Field(default="1.0", description="Contract version.")
    record_id: Id = Field(description="Unique record ID.")
    occurred_at: UtcDatetime = Field(description="Database time (now()) when written, UTC.")
    event_type: AuditEventType = Field(description="What happened.")
    actor: NonEmptyStr = Field(
        description="User ID, system, or anonymous for a failed login with no known user."
    )
    actor_role: UserRole | None = Field(
        default=None, description="Role of the user; null for system and anonymous."
    )
    incident_id: Id | None = Field(
        default=None, description="Incident ID; null for records with no incident, such as login."
    )
    result: AuditResult = Field(description="Outcome of the operation.")
    simulated: bool = Field(
        default=False,
        description="True exactly for action.simulated and isolation.released (NFR-SF-07).",
    )
    details: dict[str, JsonScalar] = Field(
        default_factory=dict,
        description="For example previous and new state, scenario ID, window ID, reason. "
        "Never passwords, hashes or session tokens.",
    )

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.simulated != (self.event_type in SIMULATED_EVENT_TYPES):
            raise ValueError(
                "simulated must be true for action.simulated and isolation.released only"
            )
        if self.event_type in INCIDENT_SCOPED_EVENT_TYPES and self.incident_id is None:
            raise ValueError(f"{self.event_type} requires incident_id")
        if (self.actor in NON_USER_ACTORS) != (self.actor_role is None):
            raise ValueError("actor_role must be null exactly when actor is system or anonymous")
        return self
