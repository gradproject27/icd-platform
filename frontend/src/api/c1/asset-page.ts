/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * The five levels of NIST SP 800-30, lowest first (contracts 1.9).
 *
 * This interface was referenced by `AssetPage`'s JSON-Schema
 * via the `definition` "Level".
 */
export type Level = "very_low" | "low" | "moderate" | "high" | "very_high";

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
  /**
   * The last one.
   */
  confirmation?: Confirmation | null;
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
   * Business facts behind the impact; null until entered.
   */
  profile?: BusinessProfile | null;
  /**
   * Never isolated, blocked or disabled automatically.
   */
  protected?: boolean;
  /**
   * Worked out from the profile; null without one.
   */
  rating?: ImpactRating | null;
  /**
   * none: no profile. unconfirmed: never confirmed. changed: the rating is not the one that was confirmed. confirmed: the Risk Owner agreed with this rating.
   */
  rating_status?: "none" | "unconfirmed" | "changed" | "confirmed";
  recovery_point_minutes?: number | null;
  recovery_time_minutes?: number | null;
  updated_at: string;
  updated_by: string;
  version: number;
}
/**
 * The Risk Owner's agreement with a rating, as it was then.
 *
 * This interface was referenced by `AssetPage`'s JSON-Schema
 * via the `definition` "Confirmation".
 */
export interface Confirmation {
  confirmed_at: string;
  confirmed_by: string;
  note: string;
  rating: ImpactRating;
}
/**
 * Worked out by code from the profile, never typed in.
 *
 * This interface was referenced by `AssetPage`'s JSON-Schema
 * via the `definition` "ImpactRating".
 */
export interface ImpactRating {
  availability: Level;
  confidentiality: Level;
  impact: Level;
  integrity: Level;
  rules_version?: string;
  tier: number;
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
/**
 * What a person enters. The recovery time (RTO) and point (RPO) are the asset's own.
 *
 * This interface was referenced by `AssetPage`'s JSON-Schema
 * via the `definition` "BusinessProfile".
 */
export interface BusinessProfile {
  /**
   * WRT: time to check and catch up afterwards.
   */
  catch_up_minutes: number;
  /**
   * How often its data is copied.
   */
  copy_interval_minutes: number;
  /**
   * The most sensitive data it holds.
   */
  data_class:
    | "payment"
    | "customer_personal"
    | "staff_personal"
    | "credentials"
    | "limited_personal"
    | "internal"
    | "encrypted_copies"
    | "public"
    | "synthetic";
  /**
   * Assets it cannot work without.
   *
   * @maxItems 64
   */
  depends_on?: string[];
  integrity: Level;
  /**
   * MTD: the longest the business can be without it.
   */
  max_downtime_minutes: number;
  /**
   * The business service it belongs to, such as Payments.
   */
  service: string;
  /**
   * @maxItems 64
   */
  standards?: string[];
}
