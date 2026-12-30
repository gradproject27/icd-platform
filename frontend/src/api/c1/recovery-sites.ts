/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * By fixed limits on the maximum downtime and the recovery point; the prices are not ICD's.
 */
export interface RecoverySites {
  items: SiteAdvice[];
  /**
   * The most expensive kind that the budget allows.
   */
  limit: "cold" | "warm" | "hot" | "mirrored";
  sites: {
    [k: string]: string | undefined;
  };
  without_profile: string[];
}
/**
 * This interface was referenced by `RecoverySites`'s JSON-Schema
 * via the `definition` "SiteAdvice".
 */
export interface SiteAdvice {
  affordable: boolean;
  asset_id: string;
  business_function: string;
  max_downtime_minutes: number;
  /**
   * What follows when the budget does not reach it.
   */
  problem: string | null;
  reason: string;
  recovery_point_minutes: number | null;
  /**
   * A place shared with other companies is enough.
   */
  shared: boolean;
  site: "cold" | "warm" | "hot" | "mirrored";
}
