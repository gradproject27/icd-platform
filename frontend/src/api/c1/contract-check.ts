/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * Fixed rules for English texts. The text is not stored. It is no legal advice.
 */
export interface ContractCheck {
  found: string[];
  missing: MissingClause[];
  /**
   * @maxItems 200
   */
  vague: VagueClause[];
}
/**
 * This interface was referenced by `ContractCheck`'s JSON-Schema
 * via the `definition` "MissingClause".
 */
export interface MissingClause {
  what: string;
  why: string;
}
/**
 * This interface was referenced by `ContractCheck`'s JSON-Schema
 * via the `definition` "VagueClause".
 */
export interface VagueClause {
  better: string;
  line: number;
  sentence: string;
  why: string;
  words: string;
}
