/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * Risk level derived from the score by C3's configurable thresholds (FR-20).
 *
 * This interface was referenced by `CampaignList`'s JSON-Schema
 * via the `definition` "RiskLevel".
 */
export type RiskLevel = "low" | "medium" | "high";
/**
 * Lifecycle state (FR-31, TD-11). new replaces the former name Detected.
 *
 * This interface was referenced by `CampaignList`'s JSON-Schema
 * via the `definition` "IncidentStatus".
 */
export type IncidentStatus =
  "new" | "under_analysis" | "awaiting_human_decision" | "response_in_progress" | "escalated" | "resolved" | "closed";

export interface CampaignList {
  /**
   * Values too common to join anything.
   */
  ignored: GraphEntity[];
  /**
   * Incidents that were compared.
   */
  incidents: number;
  items: Campaign[];
}
/**
 * This interface was referenced by `CampaignList`'s JSON-Schema
 * via the `definition` "GraphEntity".
 */
export interface GraphEntity {
  incidents: number;
  kind: "src_ip" | "user" | "host" | "dst_ip";
  value: string;
}
/**
 * The ID is that of its earliest incident, so it stays while the campaign grows.
 *
 * This interface was referenced by `CampaignList`'s JSON-Schema
 * via the `definition` "Campaign".
 */
export interface Campaign {
  campaign_id: string;
  first_event_at: string;
  /**
   * Earliest first.
   */
  incidents: GraphIncident[];
  last_event_at: string;
  /**
   * What joins them.
   */
  shared: GraphEntity[];
  /**
   * Hosts in their suspicious events.
   */
  targets: string[];
}
/**
 * This interface was referenced by `CampaignList`'s JSON-Schema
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
