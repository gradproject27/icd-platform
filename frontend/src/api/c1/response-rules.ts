/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * What opens a response window. The safety gate and a person's decision stay the same.
 *
 * This interface was referenced by `ResponseRules`'s JSON-Schema
 * via the `definition` "Rule".
 */
export type Rule = "risk_high" | "attack";
/**
 * The five levels of NIST SP 800-30, lowest first (contracts 1.9).
 *
 * This interface was referenced by `ResponseRules`'s JSON-Schema
 * via the `definition` "Level".
 */
export type Level = "very_low" | "low" | "moderate" | "high" | "very_high";
/**
 * This interface was referenced by `ResponseRules`'s JSON-Schema
 * via the `definition` "SafetyReason".
 */
export type SafetyReason =
  | "no_target"
  | "protected_asset"
  | "protected_network"
  | "critical_asset"
  | "asset_unknown"
  | "asset_uncertain"
  | "impact_unconfirmed";

/**
 * What opens a window now, and what the other rule would have opened. Nothing is done.
 */
export interface ResponseRules {
  active: Rule;
  /**
   * Incidents with a valid analysis and a known target.
   */
  analysed: number;
  confidence_threshold: number;
  /**
   * Incidents where the two rules differ, newest first.
   *
   * @maxItems 200
   */
  only_by_attack: RuleDifference[];
  opened_by_attack: number;
  opened_by_risk: number;
  policy_version: string;
}
/**
 * This interface was referenced by `ResponseRules`'s JSON-Schema
 * via the `definition` "RuleDifference".
 */
export interface RuleDifference {
  asset_id: string | null;
  /**
   * false: the window opens and waits for a person.
   */
  automatic_allowed: boolean;
  certainty: Level;
  harm: Level;
  host: string;
  incident_id: string;
  incident_type: string | null;
  risk: Level;
  safety_reasons: SafetyReason[];
  tier: number | null;
}
