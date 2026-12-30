/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * How the analysis confidence was reached (P0-01). Three separate judgements, never one
 * number: how sure the detection is, how far the evidence supports the report, and the business
 * risk, which is in the incident's risk and does not use the other two.
 */
export interface ConfidenceEvidence {
  /**
   * Register entries behind the latest score.
   */
  assets: RatedAsset[] | null;
  /**
   * Parts of the evidence confidence; null for reports stored before evidence-v1.
   */
  basis: ConfidenceBasis | null;
  confidence: number | null;
}
/**
 * A match as stored with a risk assessment.
 *
 * This interface was referenced by `ConfidenceEvidence`'s JSON-Schema
 * via the `definition` "RatedAsset".
 */
export interface RatedAsset {
  asset_id?: string | null;
  asset_version?: number | null;
  business_function?: string | null;
  criticality_tier?: number | null;
  environment?: string | null;
  explanation: string;
  /**
   * The Risk Owner has confirmed the present impact of the asset; null when no asset is certain, or the match was stored before ICD kept this.
   */
  impact_confirmed?: boolean | null;
  /**
   * The host or address in the events that was looked up.
   */
  name: string;
  owner?: string | null;
  protected?: boolean;
  /**
   * matched: a host name or a fixed address valid at that time. uncertain: only an address that may change hands. ambiguous: the names point to different assets.
   */
  status: "matched" | "uncertain" | "ambiguous" | "unknown";
}
/**
 * Everything the number was made from, stored with the report so it can be explained.
 *
 * This interface was referenced by `ConfidenceEvidence`'s JSON-Schema
 * via the `definition` "ConfidenceBasis".
 */
export interface ConfidenceBasis {
  completeness: number;
  confidence: number;
  evidence_config_version: string;
  grounding_rate: number;
  insufficient_evidence: boolean;
  judged_events: number;
  missing: {
    [k: string]: number | undefined;
  };
  not_recorded_by_source: string[];
  required_fields: string[];
  source_kind: string;
}
