/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * The five levels of NIST SP 800-30, lowest first (contracts 1.9).
 *
 * This interface was referenced by `RiskRegister`'s JSON-Schema
 * via the `definition` "Level".
 */
export type Level = "very_low" | "low" | "moderate" | "high" | "very_high";
/**
 * Risk level derived from the score by C3's configurable thresholds (FR-20).
 *
 * This interface was referenced by `RiskRegister`'s JSON-Schema
 * via the `definition` "RiskLevel".
 */
export type RiskLevel = "low" | "medium" | "high";
/**
 * Simulated response catalogue v0 (OD-20). Anything else is rejected (FR-44).
 *
 * This interface was referenced by `RiskRegister`'s JSON-Schema
 * via the `definition` "ScenarioId".
 */
export type ScenarioId = "S1" | "S2" | "S3" | "S4";

export interface RiskRegister {
  /**
   * Before the filter by state.
   */
  by_state: {
    [k: string]: number | undefined;
  };
  /**
   * Highest risk first.
   */
  items: Risk[];
  limit: number;
  max_accepted_days: number;
  offset: number;
  total: number;
}
/**
 * This interface was referenced by `RiskRegister`'s JSON-Schema
 * via the `definition` "Risk".
 */
export interface Risk {
  /**
   * For an incident only.
   */
  after_response: RiskAfterResponse | null;
  asset_id: string | null;
  close_reason: string | null;
  closed_at: string | null;
  closed_by: string | null;
  created_at: string;
  created_by: string;
  description: string;
  incident_id: string | null;
  level: Level;
  level_reason: string;
  /**
   * The day of the treatment has passed.
   */
  overdue: boolean;
  /**
   * Business owner of the risk; null = nobody is named.
   */
  owner: string | null;
  risk_id: number;
  source: "incident" | "weakness";
  /**
   * open: no treatment yet. pending: waits for a signature.
   */
  state: "open" | "pending" | "treated" | "accepted" | "closed";
  title: string;
  /**
   * Newest first.
   */
  treatments: Treatment[];
  vulnerability_id: number | null;
}
/**
 * This interface was referenced by `RiskRegister`'s JSON-Schema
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
 * This interface was referenced by `RiskRegister`'s JSON-Schema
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
/**
 * This interface was referenced by `RiskRegister`'s JSON-Schema
 * via the `definition` "Treatment".
 */
export interface Treatment {
  /**
   * The risk that was signed.
   */
  accepted_level: Level | null;
  choice: "mitigate" | "transfer" | "avoid" | "accept";
  end_reason: string | null;
  ended_at: string | null;
  /**
   * Who takes a transferred risk, such as an insurer.
   */
  party: string | null;
  /**
   * What will be done, or why the risk can be accepted.
   */
  plan: string;
  proposed_at: string;
  proposed_by: string;
  sign_reason: string | null;
  signed_at: string | null;
  /**
   * The second person, who signed or refused.
   */
  signed_by: string | null;
  /**
   * Only accept starts as pending: it counts after a second person has signed.
   */
  state: "pending" | "active" | "refused" | "ended";
  treatment_id: number;
  /**
   * Done by this day; for accept, the last day it holds.
   */
  until: string;
}
