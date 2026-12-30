/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * Dataset an upload belongs to. Becomes Event.provenance.dataset_id.
 *
 * The same IDs as the sources in contracts/label-mapping.json, plus `fixture` for
 * synthetic test files that are already a JSON list of Events, and the LIVE_SOURCES.
 *
 * This interface was referenced by `RuleTrial`'s JSON-Schema
 * via the `definition` "DatasetSource".
 */
export type DatasetSource =
  | "fixture"
  | "precinct6"
  | "unsw-nb15"
  | "cic-ids2017"
  | "loghub-bgl"
  | "loghub-thunderbird"
  | "otrf"
  | "nf-unsw-nb15-v3"
  | "nf-cse-cic-ids2018-v3"
  | "linux-auth"
  | "web-access"
  | "windows-events"
  | "wazuh-alerts"
  | "fortigate"
  | "suricata";

export interface RuleTrial {
  dataset_id: DatasetSource;
  hours?: number | null;
  min_events?: number | null;
  rule_id: string;
  window_minutes?: number | null;
}
