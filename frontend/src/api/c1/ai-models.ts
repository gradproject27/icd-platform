/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface AiModels {
  items: AiModel[];
  suggestion: AiModelText;
}
/**
 * This interface was referenced by `AiModels`'s JSON-Schema
 * via the `definition` "AiModel".
 */
export interface AiModel {
  approved_at: string | null;
  approved_by: string | null;
  /**
   * It has written at least one stored report.
   */
  in_use: boolean;
  last_used_at: string | null;
  model_id: string;
  /**
   * Why somebody should look at it.
   */
  problem: string | null;
  /**
   * The prompt that was approved with it.
   */
  prompt_version: string | null;
  prompt_versions: string[];
  reports: number;
  /**
   * null: nobody has described this model.
   */
  text: AiModelText | null;
  /**
   * 0: not described.
   */
  version: number;
  written_by: string | null;
}
/**
 * This interface was referenced by `AiModels`'s JSON-Schema
 * via the `definition` "AiModelText".
 */
export interface AiModelText {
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
  /**
   * The person who answers for the model.
   */
  owner: string;
  purpose: string;
}
