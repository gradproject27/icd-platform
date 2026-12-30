/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface PolicyList {
  items: PolicyDocument[];
  /**
   * Controls that have no documents yet.
   */
  without: PolicyClause[];
}
/**
 * This interface was referenced by `PolicyList`'s JSON-Schema
 * via the `definition` "PolicyDocument".
 */
export interface PolicyDocument {
  approved_at: string | null;
  approved_by: string | null;
  body: string;
  /**
   * Where the document comes from.
   */
  clauses: PolicyClause[];
  control: string;
  control_title: string;
  policy_id: number;
  tier: "policy" | "standard" | "procedure";
  title: string;
  version: number;
  written_at: string;
  written_by: string;
}
/**
 * This interface was referenced by `PolicyList`'s JSON-Schema
 * via the `definition` "PolicyClause".
 */
export interface PolicyClause {
  clause: string;
  title: string;
}
