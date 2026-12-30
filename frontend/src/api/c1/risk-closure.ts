/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface RiskClosure {
  /**
   * How it was checked that the risk is gone or handled.
   */
  reason: string;
  /**
   * The finished treatment.
   */
  treatment_id: number;
}
