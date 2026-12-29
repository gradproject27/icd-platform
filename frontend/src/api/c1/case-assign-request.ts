/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface AssignRequest {
  /**
   * An active Security Analyst or Security Manager; null gives it to nobody.
   */
  assignee: string | null;
  /**
   * The owner that the page showed; 409 when it changed.
   */
  expected: string | null;
}
