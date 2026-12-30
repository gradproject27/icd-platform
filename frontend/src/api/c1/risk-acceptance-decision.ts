/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * The five levels of NIST SP 800-30, lowest first (contracts 1.9).
 *
 * This interface was referenced by `AcceptanceDecision`'s JSON-Schema
 * via the `definition` "Level".
 */
export type Level = "very_low" | "low" | "moderate" | "high" | "very_high";

/**
 * The signature of the second person, on exactly what that person has read.
 */
export interface AcceptanceDecision {
  accept: boolean;
  level: Level;
  reason: string;
  treatment_id: number;
  /**
   * Needed to accept: the last day.
   */
  until?: string | null;
}
