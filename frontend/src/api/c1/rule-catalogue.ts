/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * How serious a detection is by itself, before the asset is known (contracts 1.6).
 *
 * This interface was referenced by `RuleCatalogue`'s JSON-Schema
 * via the `definition` "Severity".
 */
export type Severity = "critical" | "high" | "medium" | "low" | "info";

export interface RuleCatalogue {
  config_version: string;
  items: DetectionRule[];
  /**
   * Of the rule file, recorded with every alert.
   */
  sha256: string;
}
/**
 * This interface was referenced by `RuleCatalogue`'s JSON-Schema
 * via the `definition` "DetectionRule".
 */
export interface DetectionRule {
  advice: string;
  alert_count: number;
  attack_type: string;
  confidence: number;
  description: string;
  false_positives: string;
  last_alert_at: string | null;
  min_events: number;
  rule_id: string;
  severity: Severity;
  sources: string[];
  technique_id: string;
  title: string;
  version: number;
  window_minutes: number;
}
