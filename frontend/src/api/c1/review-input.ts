/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface ReviewInput {
  /**
   * @maxItems 30
   */
  actions?: ReviewAction[];
  /**
   * The number of the exercise, when this was a test.
   */
  exercise_run_id?: string | null;
  lessons: string;
  /**
   * Why the attack could happen.
   */
  root_cause: string;
  /**
   * The version that was read; 0 = none.
   */
  version?: number;
}
/**
 * This interface was referenced by `ReviewInput`'s JSON-Schema
 * via the `definition` "ReviewAction".
 */
export interface ReviewAction {
  due: string;
  owner: string;
  text: string;
}
