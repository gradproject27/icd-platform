/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * The incident response team (CSIRT). A person holds a role; an ICD account is not needed.
 *
 * This interface was referenced by `CsirtRoles`'s JSON-Schema
 * via the `definition` "Role".
 */
export type Role =
  "incident_lead" | "technical_lead" | "data_protection_officer" | "legal" | "communications" | "management";

export interface CsirtRoles {
  items: CsirtRole[];
}
/**
 * This interface was referenced by `CsirtRoles`'s JSON-Schema
 * via the `definition` "CsirtRole".
 */
export interface CsirtRole {
  /**
   * When this role is called.
   */
  called: string;
  changed_at: string | null;
  changed_by: string | null;
  contact: string | null;
  deputy: string | null;
  duty: string;
  /**
   * null = nobody is named.
   */
  person: string | null;
  role: Role;
  title: string;
}
