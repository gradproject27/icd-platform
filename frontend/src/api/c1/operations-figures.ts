/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * This interface was referenced by `OperationsFigures`'s JSON-Schema
 * via the `definition` "JobKind".
 */
export type JobKind = "ingest" | "analysis" | "copilot" | "confidence";
/**
 * Dataset an upload belongs to. Becomes Event.provenance.dataset_id.
 *
 * The same IDs as the sources in contracts/label-mapping.json, plus `fixture` for
 * synthetic test files that are already a JSON list of Events, and the LIVE_SOURCES.
 *
 * This interface was referenced by `OperationsFigures`'s JSON-Schema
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
 * Whether the pipeline works. Of the uploads that arrived in the window.
 */
export interface OperationsFigures {
  alerts: number;
  decided: number;
  events: number;
  /**
   * Failed jobs by error code.
   */
  failures: ReasonCount[];
  incidents: number;
  jobs: JobFigures[];
  /**
   * Who wrote the analysis reports.
   */
  models: ModelFigures[];
  /**
   * Records that were not accepted, by reason.
   */
  rejected: ReasonCount[];
  since: string | null;
  sources: SourceFigures[];
  suspicious_events: number;
  uploads: number;
}
/**
 * This interface was referenced by `OperationsFigures`'s JSON-Schema
 * via the `definition` "ReasonCount".
 */
export interface ReasonCount {
  count: number;
  reason: string;
}
/**
 * This interface was referenced by `OperationsFigures`'s JSON-Schema
 * via the `definition` "JobFigures".
 */
export interface JobFigures {
  done: number;
  failed: number;
  kind: JobKind;
  median_seconds: number | null;
  oldest_queued_at: string | null;
  p95_seconds: number | null;
  queued: number;
  running: number;
}
/**
 * This interface was referenced by `OperationsFigures`'s JSON-Schema
 * via the `definition` "ModelFigures".
 */
export interface ModelFigures {
  generated_by: string;
  model_id: string | null;
  reports: number;
}
/**
 * This interface was referenced by `OperationsFigures`'s JSON-Schema
 * via the `definition` "SourceFigures".
 */
export interface SourceFigures {
  dataset_id: DatasetSource;
  events: number;
  last_event_at: string | null;
  last_upload_at: string;
  uploads: number;
}
