/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * Risk level derived from the score by C3's configurable thresholds (FR-20).
 *
 * This interface was referenced by `SlaReport`'s JSON-Schema
 * via the `definition` "RiskLevel".
 */
export type RiskLevel = "low" | "medium" | "high";

/**
 * The clock starts when ICD creates the incident, not when the log line was written.
 */
export interface SlaReport {
  levels: SlaLevel[];
  /**
   * Undecided incidents, most urgent first.
   */
  open: SlaIncident[];
  /**
   * Incidents without a risk level have no target.
   */
  unscored: number;
}
/**
 * This interface was referenced by `SlaReport`'s JSON-Schema
 * via the `definition` "SlaLevel".
 */
export interface SlaLevel {
  decided_in_time: number;
  decided_late: number;
  incidents: number;
  /**
   * Undecided, and past the target.
   */
  overdue: number;
  taken_in_time: number;
  taken_late: number;
  target: SlaTargetState;
  /**
   * Undecided, and still inside the target.
   */
  waiting: number;
}
/**
 * This interface was referenced by `SlaReport`'s JSON-Schema
 * via the `definition` "SlaTargetState".
 */
export interface SlaTargetState {
  changed_at: string | null;
  /**
   * Null: ICD's default.
   */
  changed_by: string | null;
  contain_minutes?: number | null;
  decide_minutes: number;
  /**
   * null keeps the target.
   */
  detect_minutes?: number | null;
  level: RiskLevel;
  recover_minutes?: number | null;
  take_minutes: number;
}
/**
 * This interface was referenced by `SlaReport`'s JSON-Schema
 * via the `definition` "SlaIncident".
 */
export interface SlaIncident {
  assignee: string | null;
  created_at: string;
  /**
   * The next target: to take it, or to decide it.
   */
  due_at: string;
  incident_id: string;
  incident_type: string | null;
  level: RiskLevel;
  overdue: boolean;
  waits_for: "take" | "decide";
}
