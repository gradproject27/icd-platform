/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * Risk level derived from the score by C3's configurable thresholds (FR-20).
 *
 * This interface was referenced by `ResponseTimeReport`'s JSON-Schema
 * via the `definition` "RiskLevel".
 */
export type RiskLevel = "low" | "medium" | "high";

/**
 * The means that MTTD, MTTC and MTTR stand for, by risk level.
 */
export interface ResponseTimeReport {
  levels: LevelTimes[];
}
/**
 * This interface was referenced by `ResponseTimeReport`'s JSON-Schema
 * via the `definition` "LevelTimes".
 */
export interface LevelTimes {
  contain: MeanTime;
  detect: MeanTime;
  incidents: number;
  level: RiskLevel;
  recover: MeanTime;
}
/**
 * This interface was referenced by `ResponseTimeReport`'s JSON-Schema
 * via the `definition` "MeanTime".
 */
export interface MeanTime {
  in_time: number;
  /**
   * Incidents behind the mean.
   */
  incidents: number;
  /**
   * null: it happened in no incident.
   */
  mean_sec: number | null;
  target_minutes: number;
}
