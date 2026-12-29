/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * Risk level derived from the score by C3's configurable thresholds (FR-20).
 *
 * This interface was referenced by `PlaybookList`'s JSON-Schema
 * via the `definition` "RiskLevel".
 */
export type RiskLevel = "low" | "medium" | "high";

export interface PlaybookList {
  items: Playbook[];
}
/**
 * This interface was referenced by `PlaybookList`'s JSON-Schema
 * via the `definition` "Playbook".
 */
export interface Playbook {
  applies_to: PlaybookScope;
  description: string;
  enabled?: boolean;
  /**
   * Runs without an open step.
   */
  finished_runs: number;
  name: string;
  playbook_id: string;
  runs: number;
  /**
   * @minItems 1
   * @maxItems 40
   */
  steps: [PlaybookStep, ...PlaybookStep[]];
  updated_at: string;
  updated_by: string;
  version: number;
}
/**
 * Which incidents a playbook is offered for. Empty lists: any.
 *
 * This interface was referenced by `PlaybookList`'s JSON-Schema
 * via the `definition` "PlaybookScope".
 */
export interface PlaybookScope {
  /**
   * @maxItems 30
   */
  incident_types?: string[];
  min_level?: RiskLevel | null;
}
/**
 * This interface was referenced by `PlaybookList`'s JSON-Schema
 * via the `definition` "PlaybookStep".
 */
export interface PlaybookStep {
  kind?: "manual" | "decision";
  title: string;
}
