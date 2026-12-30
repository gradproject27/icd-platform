/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface RegulationText {
  clauses: RegulationClause[];
  regulation: Regulation;
}
/**
 * This interface was referenced by `RegulationText`'s JSON-Schema
 * via the `definition` "RegulationClause".
 */
export interface RegulationClause {
  /**
   * Its name for links and mappings: "doc1:Article 7".
   */
  clause: string;
  clause_id: number;
  /**
   * Sentences with a word such as shall.
   */
  duties: RegulationDuty[];
  /**
   * Page of the PDF on which it starts.
   */
  page: number;
  ref: string;
  reviewed_by: string | null;
  state: "found" | "confirmed" | "rejected";
  text: string;
}
/**
 * This interface was referenced by `RegulationText`'s JSON-Schema
 * via the `definition` "RegulationDuty".
 */
export interface RegulationDuty {
  kind: "must" | "must_not";
  text: string;
}
/**
 * This interface was referenced by `RegulationText`'s JSON-Schema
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
