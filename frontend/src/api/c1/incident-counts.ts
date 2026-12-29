/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * Status of the AI analysis. Analysis failed is a status, not a lifecycle state (OD-09).
 *
 * This interface was referenced by `IncidentCounts`'s JSON-Schema
 * via the `definition` "AnalysisStatus".
 */
export type AnalysisStatus = "not_started" | "in_progress" | "succeeded" | "failed";
/**
 * Lifecycle state (FR-31, TD-11). new replaces the former name Detected.
 *
 * This interface was referenced by `IncidentCounts`'s JSON-Schema
 * via the `definition` "IncidentStatus".
 */
export type IncidentStatus =
  "new" | "under_analysis" | "awaiting_human_decision" | "response_in_progress" | "escalated" | "resolved" | "closed";
/**
 * This interface was referenced by `IncidentCounts`'s JSON-Schema
 * via the `definition` "RiskLevelFilter".
 */
export type RiskLevelFilter = "high" | "medium" | "low" | "none";
/**
 * How serious a detection is by itself, before the asset is known (contracts 1.6).
 *
 * This interface was referenced by `IncidentCounts`'s JSON-Schema
 * via the `definition` "Severity".
 */
export type Severity = "critical" | "high" | "medium" | "low" | "info";

/**
 * GET /incident-counts: totals over every stored incident, counted by the database.
 */
export interface IncidentCounts {
  alerts_by_severity: {
    [k: string]: number | undefined;
  };
  by_analysis_status: {
    [k: string]: number | undefined;
  };
  /**
   * By first event; hours with none are left out.
   */
  by_hour: HourCount[];
  by_risk_level: {
    [k: string]: number | undefined;
  };
  by_status: {
    [k: string]: number | undefined;
  };
  /**
   * Incidents that have a verdict.
   */
  by_verdict: {
    [k: string]: number | undefined;
  };
  /**
   * Where it was recorded.
   */
  correlation_config_versions: {
    [k: string]: number | undefined;
  };
  /**
   * Scored incidents only.
   */
  risk_config_versions: {
    [k: string]: number | undefined;
  };
  total: number;
  /**
   * Not resolved or closed, and nobody works on it.
   */
  unassigned_open: number;
}
/**
 * This interface was referenced by `IncidentCounts`'s JSON-Schema
 * via the `definition` "HourCount".
 */
export interface HourCount {
  count: number;
  /**
   * Start of the hour, UTC.
   */
  hour: string;
}
