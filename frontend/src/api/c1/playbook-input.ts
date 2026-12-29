/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * Risk level derived from the score by C3's configurable thresholds (FR-20).
 *
 * This interface was referenced by `PlaybookInput`'s JSON-Schema
 * via the `definition` "RiskLevel".
 */
export type RiskLevel = "low" | "medium" | "high";

export interface PlaybookInput {
  applies_to: PlaybookScope;
  description: string;
  enabled?: boolean;
  name: string;
  /**
   * @minItems 1
   * @maxItems 40
   */
  steps: [PlaybookStep, ...PlaybookStep[]];
}
/**
 * Which incidents a playbook is offered for. Empty lists: any.
 *
 * This interface was referenced by `PlaybookInput`'s JSON-Schema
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
 * This interface was referenced by `PlaybookInput`'s JSON-Schema
 * via the `definition` "PlaybookStep".
 */
export interface PlaybookStep {
  kind?: "manual" | "decision";
  title: string;
}
