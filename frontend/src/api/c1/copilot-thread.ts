/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface CopilotThread {
  /**
   * A language model that can answer is configured.
   */
  available: boolean;
  incident_id: string;
  items: CopilotTurn[];
}
/**
 * This interface was referenced by `CopilotThread`'s JSON-Schema
 * via the `definition` "CopilotTurn".
 */
export interface CopilotTurn {
  asked_at: string;
  asked_by: string;
  model_id: string | null;
  problem: string | null;
  question: string;
  statements: CopilotStatement[];
  /**
   * refused: the answer did not pass the checks and is not shown.
   */
  status: "waiting" | "answered" | "refused" | "failed";
  turn_id: number;
}
/**
 * This interface was referenced by `CopilotThread`'s JSON-Schema
 * via the `definition` "CopilotStatement".
 */
export interface CopilotStatement {
  /**
   * evidence: the cited events show it. interpretation: the model's reading.
   */
  basis: "evidence" | "interpretation";
  cited_event_ids: string[];
  text: string;
}
