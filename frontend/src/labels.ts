import type {
  AnalysisStatus,
  AuditEventType,
  AuditResult,
  IncidentStatus,
  LinkKey,
  RiskFlag,
  RiskLevel,
  ScenarioId,
  UserRole,
} from "./api/contracts";
import type { ActionState, DatasetSource, IncidentSummary, JobKind, SafetyReason, Severity, Verdict } from "./api/c1";

// The one place that maps contract enum values to UI labels. Typed with the generated enum types,
// so a value C3 adds to (or removes from) a schema is a compile error here until it is labelled.

export const INCIDENT_STATUS_LABELS: Record<IncidentStatus, string> = {
  new: "New",
  under_analysis: "Under Analysis",
  awaiting_human_decision: "Awaiting Human Decision",
  response_in_progress: "Response in Progress",
  escalated: "Escalated",
  resolved: "Resolved",
  closed: "Closed",
};

export const RISK_LEVEL_LABELS: Record<RiskLevel, string> = {
  low: "Low",
  medium: "Medium",
  high: "High",
};

/** Severity of an alert (contracts 1.6), set by the rule or the source tool. Not the risk level. */
export const SEVERITY_LABELS: Record<Severity, string> = {
  critical: "Critical",
  high: "High",
  medium: "Medium",
  low: "Low",
  info: "Info",
};

export const VERDICT_LABELS: Record<Verdict, string> = {
  true_positive: "True positive",
  benign_true_positive: "Benign true positive",
  false_positive: "False positive",
};
export const VERDICT_HELP: Record<Verdict, string> = {
  true_positive: "a real attack",
  benign_true_positive: "it happened, and it was allowed",
  false_positive: "the detection was wrong",
};

export const DETECTED_BY_LABELS: Record<IncidentSummary["detected_by"][number], string> = {
  icd_rule: "ICD rule",
  source_tool: "Source tool",
  dataset_label: "Dataset label (test data)",
};

/** Where logs come from. The first six are formats of real systems, the others are test datasets. */
export const DATASET_LABELS: Record<DatasetSource, string> = {
  "linux-auth": "Linux sign-in log",
  "web-access": "Web access log",
  "windows-events": "Windows events",
  "wazuh-alerts": "Wazuh alerts",
  fortigate: "FortiGate firewall",
  suricata: "Suricata IDS",
  fixture: "ICD example data",
  precinct6: "Precinct 6 dataset",
  "unsw-nb15": "UNSW-NB15 dataset",
  "cic-ids2017": "CIC-IDS2017 dataset",
  "loghub-bgl": "Loghub BGL dataset",
  "loghub-thunderbird": "Loghub Thunderbird dataset",
  otrf: "OTRF dataset",
  "nf-unsw-nb15-v3": "NF-UNSW-NB15 v3 dataset",
  "nf-cse-cic-ids2018-v3": "NF-CSE-CIC-IDS2018 v3 dataset",
};
/** The sources that ICD's own detection rules read. */
export const LIVE_SOURCES = ["linux-auth", "web-access", "windows-events", "wazuh-alerts", "fortigate", "suricata"] as const satisfies readonly DatasetSource[];

/** The stages of the pipeline. */
export const JOB_KIND_LABELS: Record<JobKind, string> = {
  ingest: "Read, detect and correlate",
  confidence: "Check the confidence",
  analysis: "Write the AI analysis",
  copilot: "Answer the Copilot",
};

export const ENTITY_LABELS: Record<string, string> = {
  host: "Host",
  user: "Account",
  src_ip: "Source address",
  dst_ip: "Destination address",
};

export const ACTION_STATE_LABELS: Record<ActionState, string> = {
  proposed: "Proposed",
  approved: "Approved, running",
  simulated_succeeded: "Simulated, succeeded",
  simulated_failed: "Simulated, failed",
};

export const ACTION_TRIGGER_LABELS: Record<string, string> = {
  analyst_decision: "A person approved it",
  window_expiry: "The system, at the deadline",
};

/** Why a person must decide (backend/app/response/safety.py). */
export const SAFETY_REASON_LABELS: Record<SafetyReason, string> = {
  no_target: "no target is known",
  protected_asset: "the asset is protected",
  protected_network: "the address is in a protected network",
  critical_asset: "the asset is critical (tier 1 or 2)",
  asset_unknown: "the asset is not in the register",
  asset_uncertain: "the register does not say for certain which asset it is",
  impact_unconfirmed: "the Risk Owner has not confirmed the impact of the asset",
};

export const SEVERITY_UNAVAILABLE_LABEL = "Severity unavailable";

export const ANALYSIS_STATUS_LABELS: Record<AnalysisStatus, string> = {
  not_started: "Not started",
  in_progress: "In progress",
  succeeded: "Succeeded",
  failed: "Failed",
};

// Simulated response catalogue v0 (docs/response-workflow-spec.md section 9). Every scenario is a
// simulation.
export const SCENARIO_LABELS: Record<ScenarioId, string> = {
  S1: "Keep the host isolated and flag it for investigation",
  S2: "Isolate the host and block the source IP",
  S3: "Isolate the host and disable the involved account",
  S4: "Release isolation and raise monitoring",
};

export const ROLE_LABELS: Record<UserRole, string> = {
  soc_analyst: "Security Analyst",
  soc_manager: "Security Manager",
  risk_owner: "Risk Owner",
  auditor: "Auditor",
  system_administrator: "Platform Administrator",
  // Retired; only on records written before the five roles.
  security_engineer: "Security Engineer",
};

// Audit event types (response-workflow-spec.md section 11; auth doc).
export const AUDIT_EVENT_LABELS: Record<AuditEventType, string> = {
  status_changed: "Status changed",
  transition_refused: "Transition refused",
  "analysis.failed": "Analysis failed",
  "response_window.opened": "Response window opened",
  "response_window.reminder": "Response window reminder",
  "decision.recorded": "Decision recorded",
  "decision.refused": "Decision refused",
  "response_window.expired": "Response window expired",
  expiry_duplicate_ignored: "Duplicate expiry ignored",
  "scenario.selected": "Scenario selected",
  "scenario.no_match": "No scenario matched",
  "action.simulated": "Action simulated",
  "isolation.released": "Simulated isolation released",
  "notification.sent": "Notification sent",
  "auth.login_succeeded": "Login succeeded",
  "auth.login_failed": "Login failed",
  "auth.logout": "Logout",
  "auth.lockout": "Account locked",
  "access.refused": "Access refused",
  "incident.created": "Incident created",
  "incident.updated": "Incident updated",
  "response.safety_escalated": "Automatic response refused, escalated",
  "asset.created": "Asset created",
  "asset.updated": "Asset updated",
  "asset.imported": "Assets imported",
  "user.created": "Account created",
  "user.updated": "Account changed",
  "dataset.uploaded": "Dataset uploaded",
  "analysis.requested": "Analysis requested",
  "raw_record.viewed": "Original record viewed",
  "case.assigned": "Incident owner changed",
  "case.note_added": "Note added",
  "case.verdict_recorded": "Verdict recorded",
  "incident.report_exported": "Incident report exported",
  "detection.rule_switched": "Detection rule switched",
  "expected_activity.added": "Activity marked as expected",
  "expected_activity.ended": "Expected activity ended",
  "indicator.created": "Indicator added",
  "indicator.updated": "Indicator changed",
  "indicator.imported": "Indicators imported",
  "vulnerability.changed": "Vulnerability changed",
  "vulnerability.imported": "Vulnerabilities imported",
  "case.task_added": "Task added",
  "case.task_changed": "Task changed",
  "case.deadline_changed": "Deadline changed",
  "playbook.changed": "Playbook changed",
  "playbook.started": "Playbook started",
  "shift.handed_over": "Shift handed over",
  "sla.targets_changed": "Targets changed",
  "connector.changed": "Connector changed",
  "access.reviewed": "Account reviewed",
  "copilot.asked": "Copilot asked",
  "asset.rating_confirmed": "Asset impact confirmed",
  "company.changed": "Company details changed",
  "risk.registered": "Risk put on the register",
  "risk.treatment_chosen": "Risk treatment chosen",
  "risk.acceptance_decided": "Risk acceptance signed or refused",
  "risk.acceptance_ended": "Risk acceptance ended",
  "risk.closed": "Risk closed",
  "breach.confirmed": "Breach of personal data confirmed",
  "breach.withdrawn": "Breach withdrawn",
  "csirt.changed": "Response team changed",
  "review.written": "Review written",
  "review.approved": "Review approved",
  "governance.link_added": "Clause linked to a control",
  "governance.mapping_proposed": "Mapping of two clauses proposed",
  "governance.mapping_decided": "Mapping of two clauses decided",
  "governance.regulation_added": "Regulation added",
  "governance.clauses_reviewed": "Articles confirmed or rejected",
  "governance.policy_changed": "Policy document changed",
  "governance.policy_approved": "Policy document approved",
  "governance.model_described": "AI model described",
  "governance.model_approved": "AI model approved",
  "governance.option_changed": "Budget option changed",
  "rating.round_started": "Blind rating started",
  "rating.given": "Blind rating given",
  "rating.round_ended": "Blind rating ended",
};

export const AUDIT_RESULT_LABELS: Record<AuditResult, string> = {
  success: "Success",
  failure: "Failure",
  refused: "Refused",
  ignored: "Ignored",
};

// Why C5 sent a notification (engine reasons; spec T03, T09, T11).
export const NOTIFICATION_REASON_LABELS: Record<string, string> = {
  freeze_started: "Response window opened, simulated isolation started",
  analysis_failed: "AI analysis failed: a person must decide",
  safety_escalated: "The safety policy left the decision to a person: escalated",
  no_match: "Window expired and no scenario matched: escalated",
  simulated_action_failed: "Simulated action failed: escalated",
};

// Risk factor names of C3's method (correlation-and-risk-design.md 9.3). C3's configuration has
// no labels (wireframes question 6), so these are C4 text; the raw name is shown on hover.
export const RISK_FACTOR_LABELS: Record<string, string> = {
  likelihood: "Evidence strength (L)",
  impact: "Points removed by the asset's impact (I)",
};

export const RISK_FLAG_LABELS: Record<RiskFlag, string> = {
  asset_unknown: "Asset not in the inventory: worst-case impact assumed",
  outcome_unknown: "Outcome not in the data: treated as succeeded",
  severity_default: "No severity in the data: default severity used",
  confidence_fixed: "No model confidence for an event: fixed dataset value used",
  needs_review: "Confidence uncertain at 95%: review the evidence",
  llm_pending: "Initial score: the LLM opinion has not run yet",
  llm_unavailable: "LLM opinion unavailable: initial score kept",
  impact_unconfirmed: "Impact waiting for the Risk Owner: the last confirmed one is used, or High if there is none",
  attack_type_unknown: "Attack type not known",
};

export const LINK_KEY_LABELS: Record<LinkKey, string> = {
  host: "Same host",
  ip_pair: "Same source and destination IP",
  user: "Same user",
};

// Why C5's freeze gate opened no response window (backend/app/response/freeze.py).
export const NO_FREEZE_REASON_LABELS: Record<string, string> = {
  analysis_not_valid: "The analysis is not valid",
  risk_not_high: "Risk level is not High",
  attack_not_clear: "Risk is not High, and the attack is not certain and harmful enough on the target",
  confidence_below_threshold: "Confidence is below 0.75",
  window_already_open: "A response window is already open",
  no_target_host: "No host to isolate",
};

// Page names for the app shell: sidebar links and breadcrumbs (SOC UI phase 2). The sidebar link
// names are the accessible names the tests query; do not change them.
export const PAGE_LABELS = {
  overview: "Dashboard",
  insights: "SOC Insights",
  operations: "SOC Operations",
  alerts: "Alerts",
  review: "Investigation Queue",
  incidents: "Incidents",
  cases: "Cases",
  campaigns: "Campaigns",
  hunt: "Hunt",
  evaluate: "Evaluate on History",
  rules: "Detection Rules",
  coverage: "MITRE Coverage",
  tuning: "Detection Tuning",
  shifts: "Shifts",
  threatIntel: "Threat Intel",
  graph: "Attack Graph",
  copilot: "AI Copilot",
  aiAnalysis: "AI Analysis",
  advisor: "Coverage Advisor",
  entities: "Entity Risk",
  vulnerabilities: "Vulnerabilities",
  riskRegister: "Risk Register",
  responseTeam: "Response Team",
  governance: "Governance",
  blindRating: "Blind Rating",
  playbooks: "Playbooks",
  responses: "Response Center",
  decoys: "Honeytokens",
  fileIntegrity: "File Integrity",
  getStarted: "Get Started",
  connectors: "Connectors",
  upload: "Upload",
  assets: "Assets & Hosts",
  users: "Users",
  roles: "Roles & Permissions",
  accessReview: "Access Review",
  expected: "Expected Activity",
  compliance: "Compliance",
  team: "Team Analytics",
  sla: "SLA Tracking",
  digest: "Executive Digest",
  auditLog: "Audit Log",
  configuration: "Settings",
  account: "Password",
  notFound: "Page not found",
} as const;

// Incident sub-pages, the same names as the links on the incident detail page.
export const INCIDENT_SUBPAGE_LABELS = {
  report: "AI report",
  "case-report": "Incident report",
  decision: "Pending decision",
  explanation: "Explanation",
  work: "Tasks and playbooks",
  copilot: "Copilot",
  graph: "Entity graph",
  audit: "Audit trail",
  review: "Review",
} as const;

// The first tab of the incident workspace (SOC UI phase 5): the incident detail page itself.
export const INCIDENT_DETAILS_TAB_LABEL = "Details";

// Recent decisions (GET /decisions/recent, P6). Moved unchanged from ScenarioMeta.tsx.
export const DECISION_LABELS: Record<string, string> = {
  approve: "Approved",
  reject: "Rejected",
  select: "Selected another scenario",
  no_action: "No response needed",
  system_selection: "Selected by the system at the deadline",
};
