/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * What the incident turned out to be.
 *
 * This interface was referenced by `InsightFigures`'s JSON-Schema
 * via the `definition` "Verdict".
 */
export type Verdict = "true_positive" | "benign_true_positive" | "false_positive";

export interface InsightFigures {
  alerts: number;
  /**
   * By the time ICD received them, at most 60 days.
   */
  days: DayCount[];
  decided: number;
  /**
   * What people decided about proposals.
   */
  decisions: NamedCount[];
  incident_types: NamedCount[];
  incidents: number;
  median_decide_seconds: number | null;
  median_take_seconds: number | null;
  since: string | null;
  verdicts: {
    [k: string]: number | undefined;
  };
}
/**
 * This interface was referenced by `InsightFigures`'s JSON-Schema
 * via the `definition` "DayCount".
 */
export interface DayCount {
  alerts: number;
  /**
   * YYYY-MM-DD, UTC.
   */
  day: string;
  incidents: number;
}
/**
 * This interface was referenced by `InsightFigures`'s JSON-Schema
 * via the `definition` "NamedCount".
 */
export interface NamedCount {
  count: number;
  name: string;
}
