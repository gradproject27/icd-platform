/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface HandoverList {
  items: Handover[];
  /**
   * The same figures now, for the last 8 hours.
   */
  now: {
    [k: string]: number | undefined;
  };
}
/**
 * This interface was referenced by `HandoverList`'s JSON-Schema
 * via the `definition` "Handover".
 */
export interface Handover {
  author: string;
  created_at: string;
  ends_at: string;
  /**
   * Counted by ICD when it was written.
   */
  figures: {
    [k: string]: number | undefined;
  };
  handover_id: number;
  starts_at: string;
  summary: string;
}
