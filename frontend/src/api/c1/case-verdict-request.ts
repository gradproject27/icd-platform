/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * What the incident turned out to be.
 *
 * This interface was referenced by `VerdictRequest`'s JSON-Schema
 * via the `definition` "Verdict".
 */
export type Verdict = "true_positive" | "benign_true_positive" | "false_positive";

export interface VerdictRequest {
  reason: string;
  verdict: Verdict;
}
