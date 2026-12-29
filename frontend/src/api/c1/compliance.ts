/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * Evidence for an auditor's own judgement. ICD certifies nothing.
 */
export interface Compliance {
  checked_at: string;
  controls: Control[];
}
/**
 * This interface was referenced by `Compliance`'s JSON-Schema
 * via the `definition` "Control".
 */
export interface Control {
  finding: string;
  /**
   * Related Annex A controls, 2022 edition.
   */
  iso_27001: string[];
  key: string;
  /**
   * Related CSF 2.0 categories.
   */
  nist_csf: string[];
  state: "ok" | "attention" | "unknown";
  title: string;
}
