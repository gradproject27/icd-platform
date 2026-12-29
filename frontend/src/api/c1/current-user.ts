/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * The five roles (P0-03). The first three stored values keep their older names, because
 * audit records are never rewritten; security_engineer is only read from old records and
 * cannot be given to an account any more.
 *
 * This interface was referenced by `CurrentUser`'s JSON-Schema
 * via the `definition` "UserRole".
 */
export type UserRole =
  "soc_analyst" | "soc_manager" | "system_administrator" | "risk_owner" | "auditor" | "security_engineer";

/**
 * GET /me and the answer of a login: who is signed in (P0-03).
 */
export interface CurrentUser {
  /**
   * Nothing else works until a new password is chosen.
   */
  must_change_password?: boolean;
  /**
   * What the role may do (app/auth/permissions.py). For display only: the server checks every request.
   */
  permissions?: string[];
  role: UserRole;
  user: string;
}
