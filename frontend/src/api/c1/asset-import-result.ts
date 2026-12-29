/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * A CSV import is all or nothing: with a problem, nothing is written.
 */
export interface ImportResult {
  applied: boolean;
  created: number;
  problems: ImportProblem[];
  unchanged: number;
  updated: number;
}
/**
 * This interface was referenced by `ImportResult`'s JSON-Schema
 * via the `definition` "ImportProblem".
 */
export interface ImportProblem {
  line: number;
  message: string;
}
