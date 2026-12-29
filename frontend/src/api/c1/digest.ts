/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * Risk level derived from the score by C3's configurable thresholds (FR-20).
 *
 * This interface was referenced by `Digest`'s JSON-Schema
 * via the `definition` "RiskLevel".
 */
export type RiskLevel = "low" | "medium" | "high";
/**
 * Lifecycle state (FR-31, TD-11). new replaces the former name Detected.
 *
 * This interface was referenced by `Digest`'s JSON-Schema
 * via the `definition` "IncidentStatus".
 */
export type IncidentStatus =
  "new" | "under_analysis" | "awaiting_human_decision" | "response_in_progress" | "escalated" | "resolved" | "closed";
/**
 * What the incident turned out to be.
 *
 * This interface was referenced by `Digest`'s JSON-Schema
 * via the `definition` "Verdict".
 */
export type Verdict = "true_positive" | "benign_true_positive" | "false_positive";

/**
 * One period for people who do not use ICD. No host, account or address is named.
 */
export interface Digest {
  alerts: number;
  by_level: {
    [k: string]: number | undefined;
  };
  end: string;
  events: number;
  incidents: number;
  /**
   * In the period of the same length before it.
   */
  incidents_before: number;
  median_decide_seconds: number | null;
  /**
   * The highest risk scores of the period.
   */
  notable: DigestIncident[];
  open: number;
  overdue: number;
  simulated_actions: number;
  start: string;
  top_types: NamedCount[];
  verdicts: {
    [k: string]: number | undefined;
  };
}
/**
 * This interface was referenced by `Digest`'s JSON-Schema
 * via the `definition` "DigestIncident".
 */
export interface DigestIncident {
  incident_id: string;
  incident_type: string | null;
  level: RiskLevel | null;
  score: number | null;
  status: IncidentStatus;
}
/**
 * This interface was referenced by `Digest`'s JSON-Schema
 * via the `definition` "NamedCount".
 */
export interface NamedCount {
  count: number;
  name: string;
}
