/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * The five levels of NIST SP 800-30, lowest first (contracts 1.9).
 *
 * This interface was referenced by `RiskInput`'s JSON-Schema
 * via the `definition` "Level".
 */
export type Level = "very_low" | "low" | "moderate" | "high" | "very_high";

/**
 * An incident, or a weakness with the likelihood that a person gives it.
 */
export interface RiskInput {
  /**
   * What could happen; for a weakness, why so likely.
   */
  description: string;
  incident_id?: string | null;
  /**
   * For a weakness: how likely an attack uses it and does harm. The impact comes from the asset register, and Table I-2 gives the risk.
   */
  likelihood?: Level | null;
  /**
   * Default: the owner of the asset.
   */
  owner?: string | null;
  vulnerability_id?: number | null;
}
