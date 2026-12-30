/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface RegulationList {
  items: Regulation[];
}
/**
 * This interface was referenced by `RegulationList`'s JSON-Schema
 * via the `definition` "Regulation".
 */
export interface Regulation {
  added_at: string;
  added_by: string;
  clauses: number;
  duties: number;
  filename: string;
  issuer: string | null;
  pages: number;
  regulation_id: number;
  sha256: string;
  title: string;
  /**
   * Articles that no person has looked at.
   */
  waiting: number;
}
