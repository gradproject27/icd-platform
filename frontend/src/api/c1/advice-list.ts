/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface AdviceList {
  /**
   * What was looked at.
   */
  checked: string[];
  /**
   * Most important first. Empty: nothing was found.
   */
  items: Advice[];
}
/**
 * This interface was referenced by `AdviceList`'s JSON-Schema
 * via the `definition` "Advice".
 */
export interface Advice {
  detail: string;
  key: string;
  page: string;
  severity: "high" | "medium" | "low";
  title: string;
}
