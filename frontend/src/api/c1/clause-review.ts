/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface ClauseReview {
  /**
   * @minItems 1
   * @maxItems 1000
   */
  clause_ids: [number, ...number[]];
  confirm: boolean;
}
