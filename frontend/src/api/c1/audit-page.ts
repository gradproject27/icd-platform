/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * The five roles (P0-03). The first three stored values keep their older names, because
 * audit records are never rewritten; security_engineer is only read from old records and
 * cannot be given to an account any more.
 *
 * This interface was referenced by `AuditPage`'s JSON-Schema
 * via the `definition` "UserRole".
 */
export type UserRole =
  "soc_analyst" | "soc_manager" | "system_administrator" | "risk_owner" | "auditor" | "security_engineer";
/**
 * Audit event types (response spec section 11, auth doc; incident.* proposed by C3).
 *
 * This interface was referenced by `AuditPage`'s JSON-Schema
 * via the `definition` "AuditEventType".
 */
export type AuditEventType =
  | "status_changed"
  | "transition_refused"
  | "analysis.failed"
  | "response_window.opened"
  | "response_window.reminder"
  | "decision.recorded"
  | "decision.refused"
  | "response_window.expired"
  | "expiry_duplicate_ignored"
  | "scenario.selected"
  | "scenario.no_match"
  | "action.simulated"
  | "isolation.released"
  | "notification.sent"
  | "auth.login_succeeded"
  | "auth.login_failed"
  | "auth.logout"
  | "auth.lockout"
  | "access.refused"
  | "incident.created"
  | "incident.updated"
  | "response.safety_escalated"
  | "asset.created"
  | "asset.updated"
  | "asset.imported"
  | "user.created"
  | "user.updated"
  | "dataset.uploaded"
  | "analysis.requested"
  | "raw_record.viewed"
  | "case.assigned"
  | "case.note_added"
  | "case.verdict_recorded"
  | "incident.report_exported"
  | "detection.rule_switched"
  | "expected_activity.added"
  | "expected_activity.ended"
  | "indicator.created"
  | "indicator.updated"
  | "indicator.imported"
  | "vulnerability.changed"
  | "vulnerability.imported"
  | "case.task_added"
  | "case.task_changed"
  | "case.deadline_changed"
  | "playbook.changed"
  | "playbook.started"
  | "shift.handed_over"
  | "sla.targets_changed"
  | "connector.changed"
  | "access.reviewed"
  | "copilot.asked"
  | "asset.rating_confirmed"
  | "company.changed"
  | "risk.registered"
  | "risk.treatment_chosen"
  | "risk.acceptance_decided"
  | "risk.acceptance_ended"
  | "risk.closed"
  | "breach.confirmed"
  | "breach.withdrawn"
  | "csirt.changed"
  | "review.written"
  | "review.approved"
  | "governance.link_added"
  | "governance.mapping_proposed"
  | "governance.mapping_decided"
  | "governance.regulation_added"
  | "governance.clauses_reviewed"
  | "governance.policy_changed"
  | "governance.policy_approved"
  | "governance.model_described"
  | "governance.model_approved"
  | "governance.option_changed"
  | "rating.round_started"
  | "rating.given"
  | "rating.round_ended";
/**
 * Outcome of the audited operation.
 *
 * This interface was referenced by `AuditPage`'s JSON-Schema
 * via the `definition` "AuditResult".
 */
export type AuditResult = "success" | "failure" | "refused" | "ignored";

export interface AuditPage {
  items: AuditRecordItem[];
  next_before: number | null;
}
/**
 * This interface was referenced by `AuditPage`'s JSON-Schema
 * via the `definition` "AuditRecordItem".
 */
export interface AuditRecordItem {
  record: AuditRecord;
  seq: number;
}
/**
 * A record of a security-relevant decision or action (FR-35, C-14, NFR-SF-07).
 *
 * This interface was referenced by `AuditPage`'s JSON-Schema
 * via the `definition` "AuditRecord".
 */
export interface AuditRecord {
  /**
   * User ID, system, or anonymous for a failed login with no known user.
   */
  actor: string;
  /**
   * Role of the user; null for system and anonymous.
   */
  actor_role?: UserRole | null;
  /**
   * For example previous and new state, scenario ID, window ID, reason. Never passwords, hashes or session tokens.
   */
  details?: {
    [k: string]: string | number | boolean | null | undefined;
  };
  event_type: AuditEventType;
  /**
   * Incident ID; null for records with no incident, such as login.
   */
  incident_id?: string | null;
  /**
   * Database time (now()) when written, UTC.
   */
  occurred_at: string;
  /**
   * Unique record ID.
   */
  record_id: string;
  result: AuditResult;
  /**
   * Contract version.
   */
  schema_version?: "1.0";
  /**
   * True exactly for action.simulated and isolation.released (NFR-SF-07).
   */
  simulated?: boolean;
}
