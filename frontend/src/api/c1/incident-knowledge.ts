/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * How serious a detection is by itself, before the asset is known (contracts 1.6).
 *
 * This interface was referenced by `IncidentKnowledge`'s JSON-Schema
 * via the `definition` "Severity".
 */
export type Severity = "critical" | "high" | "medium" | "low" | "info";

/**
 * What ICD knows about the values of an incident. For the reader only: neither the risk score
 * nor the model's input uses it.
 */
export interface IncidentKnowledge {
  incident_id: string;
  indicators: KnownValue[];
  /**
   * Open ones, of the assets involved.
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
  severity: Severity;
  title: string;
  vulnerability_id: number;
}
