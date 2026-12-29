/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface RuleStates {
  items: RuleState[];
}
/**
 * This interface was referenced by `RuleStates`'s JSON-Schema
 * via the `definition` "RuleState".
 */
export interface RuleState {
  changed_at: string | null;
  changed_by: string | null;
  enabled: boolean;
  /**
   * Why it was last switched; null: never.
   */
  reason: string | null;
  rule_id: string;
}
