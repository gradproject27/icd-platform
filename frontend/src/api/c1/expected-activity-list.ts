/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface ExpectedActivityList {
  items: ExpectedActivity[];
}
/**
 * This interface was referenced by `ExpectedActivityList`'s JSON-Schema
 * via the `definition` "ExpectedActivity".
 */
export interface ExpectedActivity {
  active: boolean;
  /**
   * Alerts that it marks, or marked, in its time.
   */
  alert_count: number;
  created_at: string;
  created_by: string;
  ended_at: string | null;
  ended_by: string | null;
  entry_id: number;
  expires_at: string;
  field: "host" | "src_ip" | "user";
  reason: string;
  /**
   * Null: alerts of any rule.
   */
  rule_id: string | null;
  value: string;
}
