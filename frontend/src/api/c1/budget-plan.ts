/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * The five levels of NIST SP 800-30, lowest first (contracts 1.9).
 *
 * This interface was referenced by `BudgetPlan`'s JSON-Schema
 * via the `definition` "Level".
 */
export type Level = "very_low" | "low" | "moderate" | "high" | "very_high";

/**
 * The combination with the largest fall of risk inside the budget; the cheapest one of them.
 * Points are the scores of the five levels (0, 20, 50, 80, 100). Projected, never achieved.
 */
export interface BudgetPlan {
  budget: number;
  max_options: number;
  options: BudgetOption[];
  points_after: number;
  points_before: number;
  /**
   * The open risks on the register.
   */
  risks: PlanRisk[];
  spent: number;
}
/**
 * This interface was referenced by `BudgetPlan`'s JSON-Schema
 * via the `definition` "BudgetOption".
 */
export interface BudgetOption {
  added_by: string;
  chosen: boolean;
  cost: number;
  /**
   * @minItems 1
   * @maxItems 100
   */
  effects: [Effect, ...Effect[]];
  option_id: number;
  /**
   * Why the level would fall that far.
   */
  reason: string;
  /**
   * Points of risk it takes away when it is the only one.
   */
  saved: number;
  title: string;
}
/**
 * This interface was referenced by `BudgetPlan`'s JSON-Schema
 * via the `definition` "Effect".
 */
export interface Effect {
  level_after: Level;
  risk_id: number;
}
/**
 * This interface was referenced by `BudgetPlan`'s JSON-Schema
 * via the `definition` "PlanRisk".
 */
export interface PlanRisk {
  after: Level;
  asset_id: string | null;
  before: Level;
  risk_id: number;
  title: string;
}
