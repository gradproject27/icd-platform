import type { Indicator } from "../api/c1";

export const KIND_LABELS: Record<Indicator["kind"], string> = {
  ip: "Address",
  network: "Network",
  domain: "Domain",
  url: "Web address",
  hash: "File hash",
  host: "Host",
  user: "Account",
};

/** The query on the Hunt page that finds the same value. */
export const huntFor = ({ kind, value }: Pick<Indicator, "kind" | "value">) =>
  `/hunt?q=${encodeURIComponent(kind === "ip" || kind === "network" ? `ip:${value}` : kind === "host" || kind === "user" ? `${kind}:"${value}"` : `"${value}"`)}`;
