/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * Nothing is stored: no alert, no incident, and the rule stays as it is.
 */
export interface TrialResult {
  /**
   * Alerts with the rule's own limits, on the same events.
   */
  as_shipped: number;
  as_tried: number;
  /**
   * Only the newest events were read.
   */
  capped: boolean;
  events_read: number;
  /**
   * The first 100 of the tried limits.
   */
  findings: TrialFinding[];
  rule_id: string;
}
/**
 * This interface was referenced by `TrialResult`'s JSON-Schema
 * via the `definition` "TrialFinding".
 */
export interface TrialFinding {
  entities: {
    [k: string]: string | undefined;
  };
  event_count: number;
  first_event_at: string;
  last_event_at: string;
}
