import type { Asset, AssetHistory, AssetPage, BusinessOverview, Company, ImportResult } from "./c1";
import { request } from "./client";
import { ApiError } from "./errors";

export type AssetInput = Omit<
  Asset,
  "created_at" | "updated_at" | "updated_by" | "version" | "rating" | "rating_status" | "confirmation"
>;
export type CompanyInput = Omit<Company, "updated_at" | "updated_by">;

const LONG_TIMEOUT_MS = 60_000;

const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export async function listAssets(
  { q, tier, limit, offset }: { q: string; tier: string; limit: number; offset: number },
  signal?: AbortSignal,
): Promise<AssetPage> {
  const query = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (q) query.set("q", q);
  if (tier) query.set("tier", tier);
  const page = await request<AssetPage>(`/assets?${query}`, { signal });
  if (!Array.isArray((page as Partial<AssetPage> | null)?.items)) {
    throw new ApiError("parse", "The ICD API sent an unexpected asset list.");
  }
  return page;
}

export const createAsset = (asset: AssetInput) => request<Asset>("/assets", json("POST", asset));

/** `version` is the one being changed; the API refuses when somebody changed it since. */
export function updateAsset({ asset_id, ...rest }: AssetInput, version: number): Promise<Asset> {
  return request<Asset>(`/assets/${encodeURIComponent(asset_id)}`, json("PUT", { ...rest, version }));
}

export const getAssetHistory = (assetId: string, signal?: AbortSignal) =>
  request<AssetHistory>(`/assets/${encodeURIComponent(assetId)}/history`, { signal });

/** The Risk Owner agrees with the impact of the version that was read. */
export const confirmRating = (assetId: string, version: number, note: string) =>
  request<Asset>(`/assets/${encodeURIComponent(assetId)}/confirmation`, json("POST", { version, note }));

export async function getBusinessOverview(signal?: AbortSignal): Promise<BusinessOverview> {
  const overview = await request<BusinessOverview>("/business-profile", { signal });
  if (!Array.isArray((overview as Partial<BusinessOverview> | null)?.services)) {
    throw new ApiError("parse", "The ICD API sent an unexpected business profile.");
  }
  return overview;
}

export const saveCompany = (company: CompanyInput) =>
  request<Company>("/business-profile/company", json("PUT", company));

/** All or nothing: with one problem in the file, nothing is written. */
export function importAssets(file: File, dryRun: boolean): Promise<ImportResult> {
  const form = new FormData();
  form.append("file", file);
  return request<ImportResult>(`/assets/import?dry_run=${dryRun}`, {
    method: "POST",
    body: form,
    timeoutMs: LONG_TIMEOUT_MS,
  });
}
