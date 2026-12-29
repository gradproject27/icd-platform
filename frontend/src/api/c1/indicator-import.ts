/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * All or nothing: with a problem, nothing is written.
 */
export interface IndicatorImport {
  applied: boolean;
  created: number;
  /**
   * Were on the list already.
   */
  known: number;
  problems: ImportProblem[];
}
/**
 * This interface was referenced by `IndicatorImport`'s JSON-Schema
 * via the `definition` "ImportProblem".
 */
export interface ImportProblem {
  line: number;
  message: string;
}
