/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * The five levels of NIST SP 800-30, lowest first (contracts 1.9).
 *
 * This interface was referenced by `OptionInput`'s JSON-Schema
 * via the `definition` "Level".
 */
export type Level = "very_low" | "low" | "moderate" | "high" | "very_high";

export interface OptionInput {
  cost: number;
  /**
   * @minItems 1
   * @maxItems 100
   */
  effects: [Effect, ...Effect[]];
  /**
   * Why the level would fall that far.
   */
  reason: string;
  title: string;
}
/**
 * This interface was referenced by `OptionInput`'s JSON-Schema
 * via the `definition` "Effect".
 */
export interface Effect {
  level_after: Level;
  risk_id: number;
}
