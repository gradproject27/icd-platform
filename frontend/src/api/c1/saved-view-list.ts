/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface SavedViewList {
  items: SavedView[];
}
/**
 * This interface was referenced by `SavedViewList`'s JSON-Schema
 * via the `definition` "SavedView".
 */
export interface SavedView {
  name: string;
  owner: string;
  page: "alerts" | "incidents" | "hunt" | "review" | "cases";
  /**
   * The filters, as they stand in the address.
   */
  query: string;
  shared: boolean;
  view_id: number;
}
