/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface SearchResults {
  items: SearchHit[];
}
/**
 * This interface was referenced by `SearchResults`'s JSON-Schema
 * via the `definition` "SearchHit".
 */
export interface SearchHit {
  detail: string;
  id: string;
  kind: "incident" | "alert" | "asset" | "rule" | "indicator" | "playbook";
  title: string;
}
