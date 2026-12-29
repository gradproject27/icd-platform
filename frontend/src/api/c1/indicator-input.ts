/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * How serious a detection is by itself, before the asset is known (contracts 1.6).
 *
 * This interface was referenced by `IndicatorInput`'s JSON-Schema
 * via the `definition` "Severity".
 */
export type Severity = "critical" | "high" | "medium" | "low" | "info";

export interface IndicatorInput {
  kind: "ip" | "network" | "host" | "user" | "domain" | "hash" | "url";
  note?: string | null;
  purpose?: "threat" | "decoy";
  severity?: Severity;
  source: string;
  valid_until?: string | null;
  value: string;
}
