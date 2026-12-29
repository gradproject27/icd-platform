/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * This interface was referenced by `ResponsePreview`'s JSON-Schema
 * via the `definition` "SafetyReason".
 */
export type SafetyReason =
  | "no_target"
  | "protected_asset"
  | "protected_network"
  | "critical_asset"
  | "asset_unknown"
  | "asset_uncertain"
  | "impact_unconfirmed";
/**
 * Simulated response catalogue v0 (OD-20). Anything else is rejected (FR-44).
 *
 * This interface was referenced by `ResponsePreview`'s JSON-Schema
 * via the `definition` "ScenarioId".
 */
export type ScenarioId = "S1" | "S2" | "S3" | "S4";

export interface ResponsePreview {
  asset_explanation: string;
  /**
   * Whether the system may act without a person.
   */
  automatic_allowed: boolean;
  incident_id: string;
  policy_version: string;
  safety_reasons: SafetyReason[];
  /**
   * Empty until the analysis has ended and the targets are known.
   */
  scenarios: ScenarioPreview[];
}
/**
 * A dry run. Nothing was recorded and nothing was done.
 *
 * This interface was referenced by `ResponsePreview`'s JSON-Schema
 * via the `definition` "ScenarioPreview".
 */
export interface ScenarioPreview {
  /**
   * The approval must say why.
   */
  comment_required: boolean;
  impact: string;
  /**
   * Why the scenario cannot run on this incident.
   */
  missing: string | null;
  parameters: {
    [k: string]: string | number | boolean | null | undefined;
  };
  possible: boolean;
  recommended: boolean;
  revert: string;
  scenario_id: ScenarioId;
  target: ActionTarget | null;
  title: string;
}
/**
 * Target of the simulated action (response spec section 9).
 *
 * This interface was referenced by `ResponsePreview`'s JSON-Schema
 * via the `definition` "ActionTarget".
 */
export interface ActionTarget {
  /**
   * Account to disable; S3.
   */
  account?: string | null;
  /**
   * Target host; every scenario.
   */
  host?: string | null;
  /**
   * Source IP to block; S2.
   */
  ip?: string | null;
}
