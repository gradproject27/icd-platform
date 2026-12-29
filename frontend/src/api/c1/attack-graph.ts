/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * Risk level derived from the score by C3's configurable thresholds (FR-20).
 *
 * This interface was referenced by `AttackGraph`'s JSON-Schema
 * via the `definition` "RiskLevel".
 */
export type RiskLevel = "low" | "medium" | "high";
/**
 * Lifecycle state (FR-31, TD-11). new replaces the former name Detected.
 *
 * This interface was referenced by `AttackGraph`'s JSON-Schema
 * via the `definition` "IncidentStatus".
 */
export type IncidentStatus =
  "new" | "under_analysis" | "awaiting_human_decision" | "response_in_progress" | "escalated" | "resolved" | "closed";

export interface AttackGraph {
  entities: GraphEntity[];
  incidents: GraphIncident[];
  links: GraphLink[];
  /**
   * Incidents in the window; the graph shows the riskiest.
   */
  total: number;
}
/**
 * This interface was referenced by `AttackGraph`'s JSON-Schema
 * via the `definition` "GraphEntity".
 */
export interface GraphEntity {
  incidents: number;
  kind: "src_ip" | "user" | "host" | "dst_ip";
  value: string;
}
/**
 * This interface was referenced by `AttackGraph`'s JSON-Schema
 * via the `definition` "GraphIncident".
 */
export interface GraphIncident {
  first_event_at: string;
  incident_id: string;
  incident_type: string | null;
  last_event_at: string;
  level: RiskLevel | null;
  score: number | null;
  status: IncidentStatus;
}
/**
 * This interface was referenced by `AttackGraph`'s JSON-Schema
 * via the `definition` "GraphLink".
 */
export interface GraphLink {
  events: number;
  incident_id: string;
  kind: "src_ip" | "user" | "host" | "dst_ip";
  value: string;
}
