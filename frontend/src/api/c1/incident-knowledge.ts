/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * How serious a detection is by itself, before the asset is known (contracts 1.6).
 *
 * This interface was referenced by `IncidentKnowledge`'s JSON-Schema
 * via the `definition` "Severity".
 */
export type Severity = "critical" | "high" | "medium" | "low" | "info";

/**
 * What ICD knows about the values of an incident, for the reader. The risk has already used
 * the verified weaknesses that the attack uses, and nothing else of this.
 */
export interface IncidentKnowledge {
  incident_id: string;
  indicators: KnownValue[];
  /**
   * Registered assets of the incident for which no weakness was ever recorded.
   */
  no_information: string[];
  /**
   * Not repaired, of the assets involved; verified ones first.
   */
  weaknesses: KnownWeakness[];
}
/**
 * This interface was referenced by `IncidentKnowledge`'s JSON-Schema
 * via the `definition` "KnownValue".
 */
export interface KnownValue {
  /**
   * Events of this incident that hold the value.
   */
  events: number;
  indicator_id: number;
  kind: "ip" | "network" | "host" | "user" | "domain" | "hash" | "url";
  note: string | null;
  purpose: "threat" | "decoy";
  severity: Severity;
  source: string;
  value: string;
}
/**
 * This interface was referenced by `IncidentKnowledge`'s JSON-Schema
 * via the `definition` "KnownWeakness".
 */
export interface KnownWeakness {
  asset_id: string;
  cve: string;
  cvss: number | null;
  epss: number | null;
  epss_on: string | null;
  severity: Severity;
  status: "open" | "accepted";
  title: string;
  /**
   * Only a verified one can raise the harm in a risk.
   */
  verified: boolean;
  vulnerability_id: number;
}
