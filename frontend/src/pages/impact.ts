import type { Asset } from "../api/c1";

// Words for the business profile of an asset, and the form's values as the server takes them.

export type Profile = NonNullable<Asset["profile"]>;
export type Level = Profile["integrity"];

export const LEVEL_LABELS: Record<Level, string> = {
  very_low: "Very low",
  low: "Low",
  moderate: "Moderate",
  high: "High",
  very_high: "Very high",
};
export const DATA_LABELS: Record<Profile["data_class"], string> = {
  payment: "Payment data",
  customer_personal: "Personal data of all customers",
  staff_personal: "Personal data of staff",
  credentials: "Passwords and credentials",
  limited_personal: "Names and addresses only",
  internal: "Internal data",
  encrypted_copies: "Encrypted copies",
  public: "Public data",
  synthetic: "Test data only",
};
const STATUS_TEXT = {
  none: "",
  unconfirmed: "waiting for the Risk Owner",
  changed: "changed since it was confirmed",
  confirmed: "confirmed",
};

export const impactText = (asset: Pick<Asset, "rating" | "rating_status">) =>
  asset.rating ? `${LEVEL_LABELS[asset.rating.impact]}, ${STATUS_TEXT[asset.rating_status ?? "none"]}` : "No business profile";

const listOf = (data: FormData, name: string, separator: RegExp) =>
  String(data.get(name) ?? "")
    .split(separator)
    .map((value) => value.trim())
    .filter(Boolean);

export function profileFrom(data: FormData): Profile {
  return {
    service: String(data.get("service")).trim(),
    data_class: String(data.get("data_class")) as Profile["data_class"],
    integrity: String(data.get("integrity")) as Level,
    catch_up_minutes: Number(data.get("catch_up_minutes")),
    max_downtime_minutes: Number(data.get("max_downtime_minutes")),
    copy_interval_minutes: Number(data.get("copy_interval_minutes")),
    depends_on: listOf(data, "depends_on", /[\s,;]+/),
    standards: listOf(data, "standards", /[,;]+/),
  };
}
