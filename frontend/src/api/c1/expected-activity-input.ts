/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface ExpectedActivityInput {
  /**
   * How long the explanation holds.
   */
  days: number;
  field: "host" | "src_ip" | "user";
  reason: string;
  rule_id?: string | null;
  value: string;
}
