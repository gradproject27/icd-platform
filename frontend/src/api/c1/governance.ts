/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * The five levels of NIST SP 800-30, lowest first (contracts 1.9).
 *
 * This interface was referenced by `Governance`'s JSON-Schema
 * via the `definition` "Level".
 */
export type Level = "very_low" | "low" | "moderate" | "high" | "very_high";

/**
 * ControlEvidence for a person's own judgement. ICD certifies nothing.
 */
export interface Governance {
  checked_at: string;
  controls: GovernanceControl[];
  library_version: string;
  standards: StandardState[];
}
/**
 * This interface was referenced by `Governance`'s JSON-Schema
 * via the `definition` "GovernanceControl".
 */
export interface GovernanceControl {
  clauses: ClauseLink[];
  /**
   * Until the incident has ended and its review is approved.
   */
  drift: Drift[];
  evidence: ControlEvidence;
  key: string;
  policies: PolicyMark[];
  result: "holds" | "attention" | "drift" | "unknown";
  /**
   * Risks on the register from the same attacks.
   */
  risks: RiskMark[];
  title: string;
}
/**
 * This interface was referenced by `Governance`'s JSON-Schema
 * via the `definition` "ClauseLink".
 */
export interface ClauseLink {
  /**
   * For example "pci:6.3.3" or "doc1:Article 7".
   */
  clause: string;
  linked_by: string | null;
  /**
   * null: from ICD's library.
   */
  reason: string | null;
  title: string;
}
/**
 * An attack that this control should have stopped, and that worked (M09-03).
 *
 * This interface was referenced by `Governance`'s JSON-Schema
 * via the `definition` "Drift".
 */
export interface Drift {
  asset: string;
  attack: string;
  incident_id: string;
}
/**
 * This interface was referenced by `Governance`'s JSON-Schema
 * via the `definition` "ControlEvidence".
 */
export interface ControlEvidence {
  finding: string;
  /**
   * unknown: ICD cannot see it, so a person must check.
   */
  state: "ok" | "attention" | "unknown";
}
/**
 * This interface was referenced by `Governance`'s JSON-Schema
 * via the `definition` "PolicyMark".
 */
export interface PolicyMark {
  approved: boolean;
  policy_id: number;
  tier: "policy" | "standard" | "procedure";
}
/**
 * This interface was referenced by `Governance`'s JSON-Schema
 * via the `definition` "RiskMark".
 */
export interface RiskMark {
  level: Level;
  risk_id: number;
  state: string;
  title: string;
}
/**
 * This interface was referenced by `Governance`'s JSON-Schema
 * via the `definition` "StandardState".
 */
export interface StandardState {
  about: string;
  clauses: ClauseState[];
  key: string;
  kind: "law" | "standard" | "guide" | "uploaded";
  title: string;
  url: string | null;
}
/**
 * This interface was referenced by `Governance`'s JSON-Schema
 * via the `definition` "ClauseState".
 */
export interface ClauseState {
  clause: string;
  controls: string[];
  /**
   * gap: no control helps to meet it. Otherwise its worst control.
   */
  result: "holds" | "attention" | "drift" | "unknown" | "gap";
  title: string;
}
