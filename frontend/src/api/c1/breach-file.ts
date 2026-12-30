/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * This interface was referenced by `BreachFile`'s JSON-Schema
 * via the `definition` "Law".
 */
export type Law = "egypt_pdpl" | "gdpr" | "pci_dss";
/**
 * The incident response team (CSIRT). A person holds a role; an ICD account is not needed.
 *
 * This interface was referenced by `BreachFile`'s JSON-Schema
 * via the `definition` "Role".
 */
export type Role =
  "incident_lead" | "technical_lead" | "data_protection_officer" | "legal" | "communications" | "management";

/**
 * ICD sends no report to anyone.
 */
export interface BreachFile {
  /**
   * null: nobody confirmed that data was exposed.
   */
  breach: Breach | null;
  /**
   * By the rules of each role, at this moment.
   */
  call_now: CsirtRole[];
  duties: Duty[];
  incident_id: string;
  laws: LawChoice[];
  /**
   * Attacked assets that hold personal data by the business profile. A reason to look, never a proof that data was exposed.
   */
  personal_data: PersonalData[];
  /**
   * Attacked assets whose data nobody has described.
   */
  unknown_assets: number;
  withdrawn: Breach[];
}
/**
 * This interface was referenced by `BreachFile`'s JSON-Schema
 * via the `definition` "Breach".
 */
export interface Breach {
  /**
   * When the organisation learned of it.
   */
  aware_at: string;
  confirmed_at: string;
  confirmed_by: string;
  /**
   * A high risk for the people, by the judgement of a person.
   */
  high_risk: boolean;
  laws: Law[];
  /**
   * How many people; null = not known yet.
   */
  people: number | null;
  what: string;
  withdraw_reason: string | null;
  withdrawn_at: string | null;
  withdrawn_by: string | null;
}
/**
 * This interface was referenced by `BreachFile`'s JSON-Schema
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
/**
 * One thing that a law asks for. Without a fixed period there is no clock, only the duty.
 *
 * This interface was referenced by `BreachFile`'s JSON-Schema
 * via the `definition` "Duty".
 */
export interface Duty {
  clause: string;
  /**
   * The running deadline; null = no clock.
   */
  deadline_id: number | null;
  due_at: string | null;
  key: string;
  law: Law;
  met_at: string | null;
  met_by: string | null;
  period: string;
  role: Role;
  text: string;
}
/**
 * This interface was referenced by `BreachFile`'s JSON-Schema
 * via the `definition` "LawChoice".
 */
export interface LawChoice {
  applies: string;
  law: Law;
  title: string;
}
/**
 * This interface was referenced by `BreachFile`'s JSON-Schema
 * via the `definition` "PersonalData".
 */
export interface PersonalData {
  asset_id: string;
  holds: string;
}
