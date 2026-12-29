/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * Shows how the work is spread, so that it can be shared better. It ranks nobody.
 */
export interface TeamFigures {
  members: MemberFigures[];
  without_owner: number;
}
/**
 * This interface was referenced by `TeamFigures`'s JSON-Schema
 * via the `definition` "MemberFigures".
 */
export interface MemberFigures {
  /**
   * Decisions that this person recorded in the window.
   */
  decided: number;
  notes: number;
  open: number;
  overdue: number;
  user: string;
  verdicts: number;
}
