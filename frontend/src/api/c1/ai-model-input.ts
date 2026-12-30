/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface AiModelInput {
  /**
   * Which data it gets, and how that is kept small.
   */
  data: string;
  /**
   * What protects it from instructions in the data.
   */
  injection: string;
  /**
   * What the laws on personal data ask here.
   */
  laws: string;
  /**
   * What it may never do by itself.
   */
  limits: string;
  model_id: string;
  /**
   * The person who answers for the model.
   */
  owner: string;
  purpose: string;
  version?: number;
}
