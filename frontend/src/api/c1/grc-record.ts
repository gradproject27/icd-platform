/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * How serious a detection is by itself, before the asset is known (contracts 1.6).
 *
 * This interface was referenced by `GrcRecord`'s JSON-Schema
 * via the `definition` "Severity".
 */
export type Severity = "critical" | "high" | "medium" | "low" | "info";
/**
 * The five levels of NIST SP 800-30, lowest first (contracts 1.9).
 *
 * This interface was referenced by `GrcRecord`'s JSON-Schema
 * via the `definition` "Level".
 */
export type Level = "very_low" | "low" | "moderate" | "high" | "very_high";
/**
 * Risk level derived from the score by C3's configurable thresholds (FR-20).
 *
 * This interface was referenced by `GrcRecord`'s JSON-Schema
 * via the `definition` "RiskLevel".
 */
export type RiskLevel = "low" | "medium" | "high";
/**
 * Simulated response catalogue v0 (OD-20). Anything else is rejected (FR-44).
 *
 * This interface was referenced by `GrcRecord`'s JSON-Schema
 * via the `definition` "ScenarioId".
 */
export type ScenarioId = "S1" | "S2" | "S3" | "S4";

/**
 * One incident in the words of a GRC tool (M01-05). ICD offers it and sends it nowhere.
 */
export interface GrcRecord {
  alerts: GrcAlert[];
  breach: "none" | "confirmed" | "withdrawn";
  /**
   * S1 to S3; null = no isolation chosen.
   */
  containment_action: string | null;
  containment_status: "not_contained" | "contained_simulated";
  exercise_run_id: string | null;
  /**
   * Summary by the AI; a draft, never a decision.
   */
  explanation: string | null;
  /**
   * The model.
   */
  explanation_by: string | null;
  format?: "icd-grc-incident-1";
  generated_at: string;
  incident_id: string;
  incident_type: string | null;
  /**
   * Of the first alert that names one.
   */
  mitre_technique_id: string | null;
  mitre_technique_ids: string[];
  mttc_sec: number | null;
  mttd_sec: number;
  mttr_sec: number | null;
  residual: RiskAfterResponse;
  /**
   * The level after the response, or none.
   */
  residual_status: string;
  review_approved: boolean;
  /**
   * Of the five levels of NIST SP 800-30.
   */
  risk_level: string | null;
  /**
   * Of the asset that decides the risk.
   */
  risk_reasons: string[];
  status: string;
  /**
   * ID in the asset register.
   */
  target_asset: string | null;
  target_host: string | null;
}
/**
 * This interface was referenced by `GrcRecord`'s JSON-Schema
 * via the `definition` "GrcAlert".
 */
export interface GrcAlert {
  alert_id: string;
  first_event_at: string;
  mitre_technique_id: string | null;
  severity: Severity | null;
  title: string;
}
/**
 * This interface was referenced by `GrcRecord`'s JSON-Schema
 * via the `definition` "RiskAfterResponse".
 */
export interface RiskAfterResponse {
  explanation: string;
  incident_id: string;
  /**
   * null while nothing is isolated.
   */
  projected: ProjectedRisk | null;
  /**
   * The simulated action behind it; null while a response window holds the host.
   */
  scenario_id: ScenarioId | null;
}
/**
 * What isolating one host would do to the risk. A projection: no real system is touched.
 *
 * This interface was referenced by `GrcRecord`'s JSON-Schema
 * via the `definition` "ProjectedRisk".
 */
export interface ProjectedRisk {
  after: Level;
  after_level: RiskLevel;
  after_score: number;
  before: Level;
  before_score: number;
  /**
   * The host that is isolated.
   */
  host: string;
  reason: string;
}
