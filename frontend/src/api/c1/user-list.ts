/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * The five roles (P0-03). The first three stored values keep their older names, because
 * audit records are never rewritten; security_engineer is only read from old records and
 * cannot be given to an account any more.
 *
 * This interface was referenced by `UserList`'s JSON-Schema
 * via the `definition` "UserRole".
 */
export type UserRole =
  "soc_analyst" | "soc_manager" | "system_administrator" | "risk_owner" | "auditor" | "security_engineer";

export interface UserList {
  items: UserAccount[];
}
/**
 * This interface was referenced by `UserList`'s JSON-Schema
 * via the `definition` "UserAccount".
 */
export interface UserAccount {
  created_at: string;
  disabled: boolean;
  locked: boolean;
  must_change_password: boolean;
  role: UserRole;
  updated_at: string;
  username: string;
}
