/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface TreatmentInput {
  choice: "mitigate" | "transfer" | "avoid" | "accept";
  /**
   * Needed to transfer, and only then.
   */
  party?: string | null;
  plan: string;
  /**
   * Done by this day; for accept, the last day it would hold.
   */
  until: string;
}
