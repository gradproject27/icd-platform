/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface IncidentReview {
  /**
   * The facts of the incident are not the ones that were approved.
   */
  changed_since_approval: boolean;
  checks: TimeCheck[];
  findings: Finding[];
  /**
   * An approval waits until the case has ended.
   */
  finished: boolean;
  incident_id: string;
  /**
   * The recovery time that the business profile of the target allows.
   */
  recovery_limit: string | null;
  timeline: TimelineEntry[];
  times: ResponseTimes;
  what: string;
  written: WrittenReview | null;
}
/**
 * This interface was referenced by `IncidentReview`'s JSON-Schema
 * via the `definition` "TimeCheck".
 */
export interface TimeCheck {
  /**
   * null: it has not happened, or there is no target.
   */
  met: boolean | null;
  seconds: number | null;
  step: "detect" | "contain" | "recover";
  /**
   * null: the incident has no risk level.
   */
  target_minutes: number | null;
}
/**
 * Found by a rule in the records of the incident.
 *
 * This interface was referenced by `IncidentReview`'s JSON-Schema
 * via the `definition` "Finding".
 */
export interface Finding {
  kind: "good" | "improve";
  /**
   * A change to propose, such as to a playbook.
   */
  proposal: string | null;
  text: string;
}
/**
 * This interface was referenced by `IncidentReview`'s JSON-Schema
 * via the `definition` "TimelineEntry".
 */
export interface TimelineEntry {
  at: string;
  text: string;
  /**
   * null: the system, or the attacker.
   */
  who: string | null;
}
/**
 * Seconds, from the stored moments of one incident. null: it has not happened.
 *
 * This interface was referenced by `IncidentReview`'s JSON-Schema
 * via the `definition` "ResponseTimes".
 */
export interface ResponseTimes {
  /**
   * First simulated isolation.
   */
  contained_at: string | null;
  /**
   * ICD created the incident.
   */
  detected_at: string;
  /**
   * The first log line of the attack.
   */
  first_event_at: string;
  /**
   * Detection to containment (simulated).
   */
  mttc_sec: number | null;
  /**
   * First event to detection. Large for an old log file.
   */
  mttd_sec: number;
  /**
   * Detection to the end of the case in ICD.
   */
  mttr_sec: number | null;
  /**
   * Resolved or closed by a person.
   */
  recovered_at: string | null;
}
/**
 * This interface was referenced by `IncidentReview`'s JSON-Schema
 * via the `definition` "WrittenReview".
 */
export interface WrittenReview {
  actions: ReviewAction[];
  approved_at: string | null;
  approved_by: string | null;
  exercise_run_id: string | null;
  lessons: string;
  root_cause: string;
  version: number;
  written_at: string;
  written_by: string;
}
/**
 * This interface was referenced by `IncidentReview`'s JSON-Schema
 * via the `definition` "ReviewAction".
 */
export interface ReviewAction {
  due: string;
  owner: string;
  text: string;
}
