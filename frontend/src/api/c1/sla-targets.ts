/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * Risk level derived from the score by C3's configurable thresholds (FR-20).
 *
 * This interface was referenced by `SlaTargets`'s JSON-Schema
 * via the `definition` "RiskLevel".
 */
export type RiskLevel = "low" | "medium" | "high";

export interface SlaTargets {
  /**
   * @minItems 1
   * @maxItems 3
   */
  items: [SlaTarget] | [SlaTarget, SlaTarget] | [SlaTarget, SlaTarget, SlaTarget];
}
/**
 * This interface was referenced by `SlaTargets`'s JSON-Schema
 * via the `definition` "SlaTarget".
 */
export interface SlaTarget {
  contain_minutes?: number | null;
  decide_minutes: number;
  /**
   * null keeps the target.
   */
  detect_minutes?: number | null;
  level: RiskLevel;
  recover_minutes?: number | null;
  take_minutes: number;
}
