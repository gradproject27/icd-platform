/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface CaseWork {
  deadlines: CaseDeadline[];
  incident_id: string;
  runs: PlaybookRun[];
  tasks: CaseTask[];
}
/**
 * This interface was referenced by `CaseWork`'s JSON-Schema
 * via the `definition` "CaseDeadline".
 */
export interface CaseDeadline {
  created_by: string;
  deadline_id: number;
  due_at: string;
  /**
   * Set when a confirmed breach started it.
   */
  duty: string | null;
  met_at: string | null;
  met_by: string | null;
  name: string;
  starts_at: string;
}
/**
 * This interface was referenced by `CaseWork`'s JSON-Schema
 * via the `definition` "PlaybookRun".
 */
export interface PlaybookRun {
  name: string;
  playbook_id: string;
  playbook_version: number;
  run_id: number;
  started_at: string;
  started_by: string;
}
/**
 * This interface was referenced by `CaseWork`'s JSON-Schema
 * via the `definition` "CaseTask".
 */
export interface CaseTask {
  created_at: string;
  created_by: string;
  finished_at: string | null;
  finished_by: string | null;
  kind: "manual" | "decision";
  note: string | null;
  run_id: number | null;
  state: "open" | "done" | "skipped";
  task_id: number;
  title: string;
}
