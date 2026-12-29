/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * How serious a detection is by itself, before the asset is known (contracts 1.6).
 *
 * This interface was referenced by `IncidentEventList`'s JSON-Schema
 * via the `definition` "Severity".
 */
export type Severity = "critical" | "high" | "medium" | "low" | "info";
/**
 * Dataset label of an event. A missing label is unlabelled, never inferred (OD-21).
 *
 * This interface was referenced by `IncidentEventList`'s JSON-Schema
 * via the `definition` "LabelStatus".
 */
export type LabelStatus = "flagged" | "unflagged" | "unlabelled";
/**
 * The entity key that linked an event to the incident (NFR-SF-05).
 *
 * This interface was referenced by `IncidentEventList`'s JSON-Schema
 * via the `definition` "LinkKey".
 */
export type LinkKey = "host" | "ip_pair" | "user";
/**
 * Why an event belongs to an incident. Context events are never treated as malicious.
 *
 * This interface was referenced by `IncidentEventList`'s JSON-Schema
 * via the `definition` "EventRole".
 */
export type EventRole = "flagged" | "context";

/**
 * GET /incidents/{incident_id}/events: the incident's events, oldest first.
 */
export interface IncidentEventList {
  items: IncidentEventItem[];
  limit: number;
  offset: number;
  /**
   * Events linked to the incident, on every page together.
   */
  total: number;
}
/**
 * One linked event with the role and link keys from the incident.
 *
 * This interface was referenced by `IncidentEventList`'s JSON-Schema
 * via the `definition` "IncidentEventItem".
 */
export interface IncidentEventItem {
  event: Event;
  link_keys: LinkKey[];
  role: EventRole;
}
/**
 * One normalized security event (FR-02, FR-04, FR-05, FR-40, FR-41, OD-21, TD-12).
 *
 * This interface was referenced by `IncidentEventList`'s JSON-Schema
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
 * This interface was referenced by `IncidentEventList`'s JSON-Schema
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
 * This interface was referenced by `IncidentEventList`'s JSON-Schema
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
 * This interface was referenced by `IncidentEventList`'s JSON-Schema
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
