/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * The five levels of NIST SP 800-30, lowest first (contracts 1.9).
 *
 * This interface was referenced by `BusinessOverview`'s JSON-Schema
 * via the `definition` "Level".
 */
export type Level = "very_low" | "low" | "moderate" | "high" | "very_high";

/**
 * The company, its services and what a person still has to do.
 */
export interface BusinessOverview {
  company: Company | null;
  services: ServiceSummary[];
  /**
   * Assets that two or more others cannot work without.
   */
  single_points_of_failure: string[];
  waiting_for_confirmation: string[];
  without_profile: string[];
}
/**
 * This interface was referenced by `BusinessOverview`'s JSON-Schema
 * via the `definition` "Company".
 */
export interface Company {
  name: string;
  sector: string;
  size: "small" | "medium" | "large";
  updated_at: string;
  updated_by: string;
}
/**
 * This interface was referenced by `BusinessOverview`'s JSON-Schema
 * via the `definition` "ServiceSummary".
 */
export interface ServiceSummary {
  assets: ServiceAsset[];
  impact: Level;
  service: string;
}
/**
 * This interface was referenced by `BusinessOverview`'s JSON-Schema
 * via the `definition` "ServiceAsset".
 */
export interface ServiceAsset {
  asset_id: string;
  business_function: string;
  criticality_tier: number;
  impact: Level;
  rating_status: "none" | "unconfirmed" | "changed" | "confirmed";
  /**
   * Assets that stop when this one stops.
   */
  stops: string[];
}
