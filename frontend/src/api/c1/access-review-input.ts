/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface AccessReviewInput {
  note?: string | null;
  outcome: "keep" | "change";
  username: string;
}
