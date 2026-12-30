/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface RoundInput {
  /**
   * How many incidents ICD picks: the same number of each level where possible, the newest first. Ignored when incident_ids are given.
   */
  count?: number;
  /**
   * @maxItems 100
   */
  incident_ids?: string[];
  title: string;
}
