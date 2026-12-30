import type { AuditEventType, AuditRecord } from "../api/contracts";

// Groups for the audit view's filter (S8-D11), from response-workflow-spec.md section 11 and the
// auth doc. Typed on the generated enum, so a new event type is a compile error until grouped.

export type AuditGroup = "lifecycle" | "case" | "decisions" | "window" | "actions" | "notifications" | "access" | "data" | "detection" | "administration";

export const AUDIT_GROUP_LABELS: Record<AuditGroup, string> = {
  lifecycle: "Lifecycle",
  case: "Case work",
  decisions: "Decisions",
  window: "Response window",
  actions: "Simulated actions",
  notifications: "Notifications",
  access: "Sign-in and access",
  data: "Data and analysis",
  detection: "Detection and intelligence",
  administration: "Assets, accounts and settings",
};

export const AUDIT_GROUP_OF: Record<AuditEventType, AuditGroup> = {
  status_changed: "lifecycle",
  transition_refused: "lifecycle",
  "analysis.failed": "lifecycle",
  "incident.created": "lifecycle",
  "incident.updated": "lifecycle",
  "decision.recorded": "decisions",
  "decision.refused": "decisions",
  "response_window.opened": "window",
  "response_window.reminder": "window",
  "response_window.expired": "window",
  expiry_duplicate_ignored: "window",
  "scenario.selected": "window",
  "scenario.no_match": "window",
  "action.simulated": "actions",
  "isolation.released": "actions",
  "notification.sent": "notifications",
  "auth.login_succeeded": "access",
  "auth.login_failed": "access",
  "auth.logout": "access",
  "auth.lockout": "access",
  "access.refused": "access",
  "response.safety_escalated": "decisions",
  "dataset.uploaded": "data",
  "analysis.requested": "data",
  "raw_record.viewed": "data",
  "case.assigned": "case",
  "case.note_added": "case",
  "case.verdict_recorded": "case",
  "incident.report_exported": "case",
  "asset.created": "administration",
  "asset.updated": "administration",
  "asset.imported": "administration",
  "user.created": "administration",
  "user.updated": "administration",
  "detection.rule_switched": "detection",
  "expected_activity.added": "detection",
  "expected_activity.ended": "detection",
  "indicator.created": "detection",
  "indicator.updated": "detection",
  "indicator.imported": "detection",
  "vulnerability.changed": "administration",
  "vulnerability.imported": "administration",
  "case.task_added": "case",
  "case.task_changed": "case",
  "case.deadline_changed": "case",
  "playbook.changed": "administration",
  "playbook.started": "case",
  "shift.handed_over": "case",
  "sla.targets_changed": "administration",
  "connector.changed": "administration",
  "access.reviewed": "administration",
  "copilot.asked": "data",
  "asset.rating_confirmed": "administration",
  "company.changed": "administration",
  "risk.registered": "case",
  "risk.treatment_chosen": "case",
  "risk.acceptance_decided": "case",
  "risk.acceptance_ended": "case",
  "risk.closed": "case",
  "breach.confirmed": "case",
  "breach.withdrawn": "case",
  "csirt.changed": "administration",
  "review.written": "case",
  "review.approved": "case",
};

/** "key: value" pairs of a record's details, in the order the server wrote them; null reads "-". */
export const detailPairs = (record: AuditRecord): [string, string][] =>
  Object.entries(record.details ?? {}).map(([key, value]) => [key, value === null || value === undefined || value === "" ? "-" : String(value)]);

/** The details for the screen: without the stored mark "label: SIMULATED", which the event names say in words. */
export const shownDetails = (record: AuditRecord): [string, string][] =>
  detailPairs(record).filter(([key, value]) => !(key === "label" && value === "SIMULATED"));
