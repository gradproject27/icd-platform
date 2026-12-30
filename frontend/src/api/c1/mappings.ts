/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface Mappings {
  /**
   * Undecided conflicts first, then other proposals.
   */
  items: ClauseMapping[];
  open_conflicts: number;
  /**
   * Clauses that no approved mapping connects to another standard.
   */
  specific: Specific[];
}
/**
 * This interface was referenced by `Mappings`'s JSON-Schema
 * via the `definition` "ClauseMapping".
 */
export interface ClauseMapping {
  decided_at: string | null;
  decided_by: string | null;
  /**
   * Of a conflict: how the company handles it.
   */
  decision: string | null;
  /**
   * What one asks and the other does not.
   */
  difference: string | null;
  /**
   * null: ICD's library, never the AI.
   */
  proposed_by: string | null;
  /**
   * Why they belong together.
   */
  reason: string;
  /**
   * partial: a control for one is not enough for both.
   */
  relation: "equivalent" | "overlapping" | "partial" | "conflicting";
  source: string;
  source_title: string;
  state: "proposed" | "approved" | "rejected";
  target: string;
  target_title: string;
}
/**
 * This interface was referenced by `Mappings`'s JSON-Schema
 * via the `definition` "Specific".
 */
export interface Specific {
  clause: string;
  title: string;
}
