/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface RoundList {
  enough_items: number;
  items: RatingRound[];
  max_items: number;
  min_items: number;
  min_raters: number;
}
/**
 * This interface was referenced by `RoundList`'s JSON-Schema
 * via the `definition` "RatingRound".
 */
export interface RatingRound {
  ended_at: string | null;
  /**
   * People who rated every item.
   */
  finished_raters: number;
  items: number;
  /**
   * False for the one who started it and saw the levels.
   */
  may_rate: boolean;
  /**
   * The risk method whose levels are compared.
   */
  method: string;
  /**
   * People who have started but not finished.
   */
  other_raters: number;
  rated_by_me: number;
  round_id: number;
  started_at: string;
  started_by: string;
  state: "open" | "closed" | "cancelled";
  title: string;
}
