/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface EventFacets {
  /**
   * Counted over the newest events only.
   */
  capped: boolean;
  /**
   * The most frequent values.
   */
  fields: {
    [k: string]: FacetValue[] | undefined;
  };
  first_event_at: string | null;
  last_event_at: string | null;
  total: number;
}
/**
 * This interface was referenced by `EventFacets`'s JSON-Schema
 * via the `definition` "FacetValue".
 */
export interface FacetValue {
  count: number;
  value: string;
}
