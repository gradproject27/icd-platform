/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * This interface was referenced by `BreachInput`'s JSON-Schema
 * via the `definition` "Law".
 */
export type Law = "egypt_pdpl" | "gdpr" | "pci_dss";

export interface BreachInput {
  aware_at: string;
  high_risk: boolean;
  /**
   * @minItems 1
   * @maxItems 3
   */
  laws: [Law] | [Law, Law] | [Law, Law, Law];
  people?: number | null;
  /**
   * Which data was exposed, and how that is known.
   */
  what: string;
}
