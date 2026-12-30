/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * The five levels of NIST SP 800-30, lowest first (contracts 1.9).
 *
 * This interface was referenced by `RatingResults`'s JSON-Schema
 * via the `definition` "Level".
 */
export type Level = "very_low" | "low" | "moderate" | "high" | "very_high";

/**
 * Agreement with people, not proof of the true risk.
 */
export interface RatingResults {
  enough_items: boolean;
  exact: RatingShare;
  icd_higher: number;
  /**
   * ICD is lower than people: the dangerous side.
   */
  icd_lower: number;
  /**
   * Largest difference first, ICD lower first.
   */
  items: RatingResult[];
  /**
   * Quadratic weighted kappa of ICD and the median: 1 is full agreement, 0 is chance. null when all levels are the same.
   */
  kappa: number | null;
  /**
   * Mean of all pairs of raters.
   */
  people_exact: number;
  /**
   * Mean of all pairs that have one.
   */
  people_kappa: number | null;
  raters: number;
  round: RatingRound;
  within_one: RatingShare;
}
/**
 * This interface was referenced by `RatingResults`'s JSON-Schema
 * via the `definition` "RatingShare".
 */
export interface RatingShare {
  count: number;
  high: number;
  /**
   * Lower end of the 95 % Wilson interval.
   */
  low: number;
  share: number;
}
/**
 * This interface was referenced by `RatingResults`'s JSON-Schema
 * via the `definition` "RatingResult".
 */
export interface RatingResult {
  icd: Level;
  incident_id: string;
  number: number;
  people: Level;
  /**
   * ICD minus people, in levels; negative: ICD is lower.
   */
  steps: number;
  votes: {
    [k: string]: number | undefined;
  };
}
/**
 * This interface was referenced by `RatingResults`'s JSON-Schema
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
