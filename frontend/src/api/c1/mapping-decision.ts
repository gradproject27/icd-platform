/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface MappingDecision {
  approve: boolean;
  /**
   * For a conflict: how the company will handle it.
   */
  decision: string;
  source: string;
  target: string;
}
