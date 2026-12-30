/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * The five levels of NIST SP 800-30, lowest first (contracts 1.9).
 *
 * This interface was referenced by `RatingSheet`'s JSON-Schema
 * via the `definition` "Level".
 */
export type Level = "very_low" | "low" | "moderate" | "high" | "very_high";

export interface RatingSheet {
  items: RatingItem[];
  round: RatingRound;
}
/**
 * This interface was referenced by `RatingSheet`'s JSON-Schema
 * via the `definition` "RatingItem".
 */
export interface RatingItem {
  facts: RatingFacts;
  mine: Level | null;
  note: string | null;
  number: number;
}
/**
 * This interface was referenced by `RatingSheet`'s JSON-Schema
 * via the `definition` "RatingFacts".
 */
export interface RatingFacts {
  assets: RatingAsset[];
  events: RatingEvent[];
  first_event_at: string;
  last_event_at: string;
  suspicious_events: number;
}
/**
 * What people wrote about the asset. ICD's impact and tier are left out on purpose.
 *
 * This interface was referenced by `RatingSheet`'s JSON-Schema
 * via the `definition` "RatingAsset".
 */
export interface RatingAsset {
  business_function?: string | null;
  data_class?: string | null;
  environment?: string | null;
  max_downtime_minutes?: number | null;
  /**
   * Masked, as in the events.
   */
  name: string;
  /**
   * Verified, and used by this attack.
   */
  open_weaknesses?: string[];
  registered: boolean;
  service?: string | null;
  /**
   * By the business owner: the damage that wrong data would do.
   */
  wrong_data_damage?: Level | null;
}
/**
 * Suspicious events that say the same, in one line.
 *
 * This interface was referenced by `RatingSheet`'s JSON-Schema
 * via the `definition` "RatingEvent".
 */
export interface RatingEvent {
  accounts: string[];
  /**
   * The first of them.
   */
  at: string;
  /**
   * What the detection rule looks for.
   */
  attack: string | null;
  /**
   * The rules that found it.
   */
  found_by: string[];
  /**
   * Masked: the same name is the same address.
   */
  source: string | null;
  summary: string;
  target: string | null;
  times: number;
}
/**
 * This interface was referenced by `RatingSheet`'s JSON-Schema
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
