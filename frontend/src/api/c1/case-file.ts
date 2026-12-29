/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * The five roles (P0-03). The first three stored values keep their older names, because
 * audit records are never rewritten; security_engineer is only read from old records and
 * cannot be given to an account any more.
 *
 * This interface was referenced by `CaseFile`'s JSON-Schema
 * via the `definition` "UserRole".
 */
export type UserRole =
  "soc_analyst" | "soc_manager" | "system_administrator" | "risk_owner" | "auditor" | "security_engineer";
/**
 * What the incident turned out to be.
 *
 * This interface was referenced by `CaseFile`'s JSON-Schema
 * via the `definition` "Verdict".
 */
export type Verdict = "true_positive" | "benign_true_positive" | "false_positive";

/**
 * The case work of one incident. All null and no notes: nobody has worked on it yet.
 */
export interface CaseFile {
  assigned_at: string | null;
  assignee: string | null;
  incident_id: string;
  /**
   * Oldest first. A note is never changed or removed.
   */
  notes: CaseNote[];
  verdict: Verdict | null;
  verdict_at: string | null;
  verdict_by: string | null;
  verdict_reason: string | null;
}
/**
 * This interface was referenced by `CaseFile`'s JSON-Schema
 * via the `definition` "CaseNote".
 */
export interface CaseNote {
  author: string;
  author_role: UserRole;
  body: string;
  created_at: string;
  note_id: number;
}
