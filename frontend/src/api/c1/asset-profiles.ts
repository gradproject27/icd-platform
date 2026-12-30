/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * The five levels of NIST SP 800-30, lowest first (contracts 1.9).
 *
 * This interface was referenced by `AssetProfiles`'s JSON-Schema
 * via the `definition` "Level".
 */
export type Level = "very_low" | "low" | "moderate" | "high" | "very_high";

export interface AssetProfiles {
  items: ProfileEntry[];
}
/**
 * One asset for other tools (a GRC platform, for example).
 *
 * This interface was referenced by `AssetProfiles`'s JSON-Schema
 * via the `definition` "ProfileEntry".
 */
export interface ProfileEntry {
  applicable_standards: string[];
  asset_id: string;
  criticality_tier: number;
  hostname: string | null;
  impact: Level | null;
  ip_or_url: string | null;
  mtd_minutes: number | null;
  rating_status: "none" | "unconfirmed" | "changed" | "confirmed";
  rpo_minutes: number | null;
  service: string | null;
}
