/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface RuleQualityList {
  items: RuleQuality[];
}
/**
 * What people decided about the incidents behind a rule's alerts. Few verdicts prove little,
 * so the counts are always shown with the share.
 *
 * This interface was referenced by `RuleQualityList`'s JSON-Schema
 * via the `definition` "RuleQuality".
 */
export interface RuleQuality {
  alerts: number;
  benign_true_positive: number;
  enabled: boolean;
  /**
   * Alerts marked as expected activity.
   */
  explained: number;
  false_positive: number;
  incidents: number;
  rule_id: string;
  source: "icd_rule" | "source_tool";
  title: string;
  true_positive: number;
  undecided: number;
}
