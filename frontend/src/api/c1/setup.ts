/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface Setup {
  steps: SetupStep[];
}
/**
 * This interface was referenced by `Setup`'s JSON-Schema
 * via the `definition` "SetupStep".
 */
export interface SetupStep {
  detail: string;
  done: boolean;
  key: string;
  /**
   * Where to do it.
   */
  page: string;
  title: string;
}
