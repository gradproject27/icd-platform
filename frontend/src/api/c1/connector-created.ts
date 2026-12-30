/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * Dataset an upload belongs to. Becomes Event.provenance.dataset_id.
 *
 * The same IDs as the sources in contracts/label-mapping.json, plus `fixture` for
 * synthetic test files that are already a JSON list of Events, and the LIVE_SOURCES.
 *
 * This interface was referenced by `ConnectorCreated`'s JSON-Schema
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

export interface ConnectorCreated {
  connector: Connector;
  /**
   * Push: shown once. ICD keeps only its hash.
   */
  token: string | null;
}
/**
 * This interface was referenced by `ConnectorCreated`'s JSON-Schema
 * via the `definition` "Connector".
 */
export interface Connector {
  connector_id: string;
  created_at: string;
  created_by: string;
  /**
   * Push: the kind of log it takes.
   */
  dataset_id: DatasetSource | null;
  delivered: number;
  enabled: boolean;
  format: ("json" | "text") | null;
  kind: "push" | "webhook";
  last_error: string | null;
  last_error_at: string | null;
  /**
   * Last file taken, or message delivered.
   */
  last_ok_at: string | null;
  name: string;
  source_host: string | null;
  /**
   * Webhook: scheme and host only; the path is secret.
   */
  target: string | null;
  /**
   * A test message was asked for and is not sent yet.
   */
  test_waiting: boolean;
}
