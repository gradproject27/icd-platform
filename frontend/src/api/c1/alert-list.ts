/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * Dataset an upload belongs to. Becomes Event.provenance.dataset_id.
 *
 * The same IDs as the sources in contracts/label-mapping.json, plus `fixture` for
 * synthetic test files that are already a JSON list of Events, and the LIVE_SOURCES.
 *
 * This interface was referenced by `AlertList`'s JSON-Schema
 * via the `definition` "DatasetSource".
 */
export type DatasetSource =
  | "fixture"
  | "precinct6"
  | "unsw-nb15"
  | "cic-ids2017"
  | "loghub-bgl"
  | "loghub-thunderbird"
  | "otrf"
  | "nf-unsw-nb15-v3"
  | "nf-cse-cic-ids2018-v3"
  | "linux-auth"
  | "web-access"
  | "windows-events"
  | "wazuh-alerts"
  | "fortigate"
  | "suricata";
/**
 * Lifecycle state (FR-31, TD-11). new replaces the former name Detected.
 *
 * This interface was referenced by `AlertList`'s JSON-Schema
 * via the `definition` "IncidentStatus".
 */
export type IncidentStatus =
  "new" | "under_analysis" | "awaiting_human_decision" | "response_in_progress" | "escalated" | "resolved" | "closed";
/**
 * How serious a detection is by itself, before the asset is known (contracts 1.6).
 *
 * This interface was referenced by `AlertList`'s JSON-Schema
 * via the `definition` "Severity".
 */
export type Severity = "critical" | "high" | "medium" | "low" | "info";

export interface AlertList {
  /**
   * Of the matching alerts.
   */
  by_severity: {
    [k: string]: number | undefined;
  };
  /**
   * Matching alerts that are marked as expected activity.
   */
  expected: number;
  items: Alert[];
  limit: number;
  offset: number;
  /**
   * Alerts that match the filters, on every page together.
   */
  total: number;
}
/**
 * One thing that a rule or a source tool found, over one or many events.
 *
 * This interface was referenced by `AlertList`'s JSON-Schema
 * via the `definition` "Alert".
 */
export interface Alert {
  alert_id: string;
  attack_type: string | null;
  /**
   * How far the rule is trusted; not a rate.
   */
  confidence: number;
  created_at: string;
  dataset_id: DatasetSource;
  /**
   * What the events share, for example src_ip.
   */
  entities: {
    [k: string]: string | undefined;
  };
  /**
   * How often it happened; a line that says 'repeated 20 times' counts as 20.
   */
  event_count: number;
  /**
   * The entry of expected activity that explains it, if any.
   */
  expected_by?: number | null;
  first_event_at: string;
  /**
   * Null only when no incident holds its events.
   */
  incident_id: string | null;
  incident_status: IncidentStatus | null;
  last_event_at: string;
  rule_id: string;
  rule_version: string;
  rules_config_version: string;
  severity: Severity;
  source: "icd_rule" | "source_tool";
  technique_id: string | null;
  title: string;
  upload_id: string;
}
