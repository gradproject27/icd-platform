/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * Dataset an upload belongs to. Becomes Event.provenance.dataset_id.
 *
 * The same IDs as the sources in contracts/label-mapping.json, plus `fixture` for
 * synthetic test files that are already a JSON list of Events, and the LIVE_SOURCES.
 *
 * This interface was referenced by `DatasetList`'s JSON-Schema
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

/**
 * GET /datasets: the choices for the upload form.
 */
export interface DatasetList {
  /**
   * Lower case, with the dot.
   */
  accepted_extensions: string[];
  items: Dataset[];
  max_upload_bytes: number;
  /**
   * Logs that do not say which server wrote them, so the upload must.
   */
  needs_source_host: DatasetSource[];
}
/**
 * This interface was referenced by `DatasetList`'s JSON-Schema
 * via the `definition` "Dataset".
 */
export interface Dataset {
  dataset_id: DatasetSource;
  /**
   * Display name.
   */
  name: string;
  /**
   * False until C2's parser for this dataset is merged. An upload is still accepted, but its job fails with no_parser.
   */
  parser_available: boolean;
}
