/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface AssetHistory {
  items: AssetRevision[];
}
/**
 * This interface was referenced by `AssetHistory`'s JSON-Schema
 * via the `definition` "AssetRevision".
 */
export interface AssetRevision {
  asset: {
    [k: string]: unknown | undefined;
  };
  changed_at: string;
  changed_by: string;
  source: string;
  version: number;
}
