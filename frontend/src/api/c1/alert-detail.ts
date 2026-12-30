/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * Dataset an upload belongs to. Becomes Event.provenance.dataset_id.
 *
 * The same IDs as the sources in contracts/label-mapping.json, plus `fixture` for
 * synthetic test files that are already a JSON list of Events, and the LIVE_SOURCES.
 *
 * This interface was referenced by `AlertDetail`'s JSON-Schema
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
 * This interface was referenced by `AlertDetail`'s JSON-Schema
 * via the `definition` "IncidentStatus".
 */
export type IncidentStatus =
  "new" | "under_analysis" | "awaiting_human_decision" | "response_in_progress" | "escalated" | "resolved" | "closed";
/**
 * How serious a detection is by itself, before the asset is known (contracts 1.6).
 *
 * This interface was referenced by `AlertDetail`'s JSON-Schema
 * via the `definition` "Severity".
 */
export type Severity = "critical" | "high" | "medium" | "low" | "info";
/**
 * Dataset label of an event. A missing label is unlabelled, never inferred (OD-21).
 *
 * This interface was referenced by `AlertDetail`'s JSON-Schema
 * via the `definition` "LabelStatus".
 */
export type LabelStatus = "flagged" | "unflagged" | "unlabelled";

export interface AlertDetail {
  alert: Alert;
  /**
   * By time, at most the first 200.
   */
  events: AlertEvent[];
  /**
   * From the rule; null for a source tool, or when the rule has changed since.
   */
  guidance: AlertGuidance | null;
  linked_event_count: number;
}
/**
 * One thing that a rule or a source tool found, over one or many events.
 *
 * This interface was referenced by `AlertDetail`'s JSON-Schema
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
/**
 * This interface was referenced by `AlertDetail`'s JSON-Schema
 * via the `definition` "AlertEvent".
 */
export interface AlertEvent {
  event: Event;
  /**
   * match: it raised the alert. before: an earlier event that the rule needed.
   */
  role: "match" | "before";
}
/**
 * One normalized security event (FR-02, FR-04, FR-05, FR-40, FR-41, OD-21, TD-12).
 *
 * This interface was referenced by `AlertDetail`'s JSON-Schema
 * via the `definition` "Event".
 */
export interface Event {
  /**
   * Rule and source-tool findings about this event (contracts 1.6); left out of the JSON when there are none.
   */
  detections?: Detection[];
  /**
   * Destination IP; null if absent.
   */
  dst_ip?: string | null;
  /**
   * Destination port; null if absent.
   */
  dst_port?: number | null;
  /**
   * Unique and stable across re-ingestion of the same record. A record without one is rejected by C2 (FR-03).
   */
  event_id: string;
  /**
   * Normalized type from C2's vocabulary; unknown when it cannot be mapped.
   */
  event_type: string;
  /**
   * Source fields that were not mapped (FR-02). Never columns listed in CON-20.
   */
  extra_fields?: {
    [k: string]: string | number | boolean | null | undefined;
  };
  /**
   * Host the event was observed on or is about; null if absent.
   */
  host?: string | null;
  /**
   * When the record was parsed (TD-12), UTC.
   */
  ingested_at: string;
  label: EventLabel;
  /**
   * Whether the account is privileged; null when the data does not say (OD-04).
   */
  privileged_user?: boolean | null;
  /**
   * Protocol; null if absent.
   */
  protocol?: string | null;
  provenance: Provenance;
  /**
   * Contract version.
   */
  schema_version?: "1.0";
  /**
   * Source IP; null if absent.
   */
  src_ip?: string | null;
  /**
   * Source port; null if absent.
   */
  src_port?: number | null;
  /**
   * Short human-readable description built by C2.
   */
  summary: string;
  /**
   * When the activity happened (event time), UTC. A record without one is rejected by C2 (FR-03).
   */
  timestamp: string;
  /**
   * Account name as in the source; null if absent.
   */
  user?: string | null;
}
/**
 * Why an event is suspicious: an ICD rule, or the source tool's own finding (contracts 1.6).
 *
 * It is never made from a dataset label, and a dataset label is never made from it.
 *
 * This interface was referenced by `AlertDetail`'s JSON-Schema
 * via the `definition` "Detection".
 */
export interface Detection {
  /**
   * MITRE ATT&CK technique name; null when none is certain.
   */
  attack_type?: string | null;
  /**
   * How far the rule is trusted, from its definition.
   */
  confidence: number;
  /**
   * The ICD rule, or the source tool's rule number.
   */
  rule_id: string;
  /**
   * Version of the rule or its rule set.
   */
  rule_version: string;
  severity: Severity;
  /**
   * Who decided.
   */
  source: "icd_rule" | "source_tool";
  /**
   * For example T1110.
   */
  technique_id?: string | null;
  /**
   * What was detected, in plain words.
   */
  title: string;
}
/**
 * The dataset label of an event (OD-21, FR-41). The system never generates labels.
 *
 * This interface was referenced by `AlertDetail`'s JSON-Schema
 * via the `definition` "EventLabel".
 */
export interface EventLabel {
  /**
   * The dataset's attack-type column, kept as an attribute.
   */
  attack_type?: string | null;
  /**
   * Always dataset: labels come only from the data (FR-41).
   */
  origin?: "dataset";
  /**
   * The label exactly as in the dataset; null only when the record had none.
   */
  raw_value?: string | null;
  status: LabelStatus;
}
/**
 * Where the event came from (FR-05).
 *
 * This interface was referenced by `AlertDetail`'s JSON-Schema
 * via the `definition` "Provenance".
 */
export interface Provenance {
  /**
   * ID of the uploaded dataset.
   */
  dataset_id: string;
  /**
   * Row number, line number or original record ID in the source file.
   */
  record_ref: string;
  /**
   * Name of the source file.
   */
  source_file: string;
  /**
   * Format of the source, for example csv.
   */
  source_format: string;
}
/**
 * This interface was referenced by `AlertDetail`'s JSON-Schema
 * via the `definition` "AlertGuidance".
 */
export interface AlertGuidance {
  advice: string;
  description: string;
  false_positives: string;
}
