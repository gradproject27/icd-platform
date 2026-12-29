/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * What ICD's own rules look for and what was found. ATT&CK has several hundred techniques;
 * a technique that is not listed here has no ICD rule and no alert.
 */
export interface Coverage {
  rules: number;
  tactics: TacticCoverage[];
  techniques_with_alert: number;
  techniques_with_rule: number;
  /**
   * Alerts without a technique.
   */
  unmapped_alerts: number;
}
/**
 * This interface was referenced by `Coverage`'s JSON-Schema
 * via the `definition` "TacticCoverage".
 */
export interface TacticCoverage {
  name: string;
  tactic_id: string;
  techniques: TechniqueCoverage[];
}
/**
 * This interface was referenced by `Coverage`'s JSON-Schema
 * via the `definition` "TechniqueCoverage".
 */
export interface TechniqueCoverage {
  alerts: number;
  last_alert_at: string | null;
  name: string;
  /**
   * Titles of the ICD rules that look for it.
   */
  rules: string[];
  rules_enabled: number;
  technique_id: string;
}
