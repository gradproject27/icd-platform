/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * The five roles (P0-03). The first three stored values keep their older names, because
 * audit records are never rewritten; security_engineer is only read from old records and
 * cannot be given to an account any more.
 *
 * This interface was referenced by `AccessReview`'s JSON-Schema
 * via the `definition` "UserRole".
 */
export type UserRole =
  "soc_analyst" | "soc_manager" | "system_administrator" | "risk_owner" | "auditor" | "security_engineer";

export interface AccessReview {
  items: ReviewedAccount[];
}
/**
 * This interface was referenced by `AccessReview`'s JSON-Schema
 * via the `definition` "ReviewedAccount".
 */
export interface ReviewedAccount {
  /**
   * Why somebody should look at it.
   */
  attention: string[];
  created_at: string;
  disabled: boolean;
  /**
   * Of the sessions that ICD still holds.
   */
  last_seen_at: string | null;
  note: string | null;
  outcome: ("keep" | "change") | null;
  reviewed_at: string | null;
  reviewed_by: string | null;
  role: UserRole;
  username: string;
}
