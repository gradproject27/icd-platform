/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * How serious a detection is by itself, before the asset is known (contracts 1.6).
 *
 * This interface was referenced by `IndicatorPage`'s JSON-Schema
 * via the `definition` "Severity".
 */
export type Severity = "critical" | "high" | "medium" | "low" | "info";

export interface IndicatorPage {
  active: number;
  items: Indicator[];
  limit: number;
  offset: number;
  /**
   * Of this page: values with a sighting.
   */
  seen: number;
  total: number;
}
/**
 * This interface was referenced by `IndicatorPage`'s JSON-Schema
 * via the `definition` "Indicator".
 */
export interface Indicator {
  active: boolean;
  created_at: string;
  created_by: string;
  indicator_id: number;
  kind: "ip" | "network" | "host" | "user" | "domain" | "hash" | "url";
  last_seen_at: string | null;
  note: string | null;
  purpose: "threat" | "decoy";
  severity: Severity;
  /**
   * Stored events that hold it. Null for a domain, hash or URL: search in Hunt.
   */
  sightings: number | null;
  source: string;
  valid_until: string | null;
  value: string;
}
