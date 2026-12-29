/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface AssetPage {
  items: Asset[];
  limit: number;
  offset: number;
  total: number;
}
/**
 * This interface was referenced by `AssetPage`'s JSON-Schema
 * via the `definition` "Asset".
 */
export interface Asset {
  asset_id: string;
  business_function: string;
  created_at: string;
  /**
   * 1 = most critical, 4 = least.
   */
  criticality_tier: number;
  environment: "production" | "staging" | "development" | "test" | "other";
  /**
   * @minItems 1
   * @maxItems 64
   */
  identifiers: [AssetIdentifier, ...AssetIdentifier[]];
  owner: string;
  /**
   * Never isolated, blocked or disabled automatically.
   */
  protected?: boolean;
  recovery_point_minutes?: number | null;
  recovery_time_minutes?: number | null;
  updated_at: string;
  updated_by: string;
  version: number;
}
/**
 * This interface was referenced by `AssetPage`'s JSON-Schema
 * via the `definition` "AssetIdentifier".
 */
export interface AssetIdentifier {
  /**
   * For an address: it is assigned to this asset only (static or reserved). An address that is not fixed never identifies an asset by itself.
   */
  fixed?: boolean;
  kind: "hostname" | "ip";
  /**
   * Start of validity, UTC. null = no known start, or, when another asset held the name before, from the moment that ended.
   */
  valid_from?: string | null;
  /**
   * End of validity, UTC (exclusive); null = still valid.
   */
  valid_to?: string | null;
  value: string;
}
