import type { Alert, CaseFile, RelatedIncidents, ResponsePreview } from "../api/c1";
import { jsonResponse } from "./fetch";
import { pathOf } from "./incidentApi";

interface Soc {
  alerts?: Alert[];
  file?: Partial<CaseFile>;
  related?: RelatedIncidents["items"];
  preview?: Partial<ResponsePreview>;
}

/** Answers what the investigation panels read about one incident, empty unless given; null for other paths. */
export function answerSoc(url: unknown, { alerts = [], file = {}, related = [], preview = {} }: Soc = {}): Response | null {
  const path = pathOf(url);
  const id = /^\/api\/incidents\/([^/]+)\//.exec(path)?.[1] ?? "";
  if (path === "/api/alerts") return jsonResponse({ items: alerts, total: alerts.length, limit: 200, offset: 0 });
  if (path === "/api/case-owners") return jsonResponse({ items: ["dana", "omar"] });
  if (path.endsWith("/related")) return jsonResponse({ items: related });
  if (path.endsWith("/risk-after-response")) return jsonResponse({ incident_id: id, projected: null, scenario_id: null, explanation: "No response was carried out, so the risk is as it was rated." });
  if (path.endsWith("/case")) return jsonResponse(caseFile(id, file));
  if (path.endsWith("/response-preview")) {
    return jsonResponse({
      incident_id: id,
      policy_version: "response-v2",
      automatic_allowed: false,
      safety_reasons: [],
      asset_explanation: "",
      scenarios: [],
      ...preview,
    });
  }
  return null;
}

export const caseFile = (id: string, file: Partial<CaseFile> = {}): CaseFile => ({
  incident_id: id,
  assignee: null,
  assigned_at: null,
  verdict: null,
  verdict_reason: null,
  verdict_by: null,
  verdict_at: null,
  notes: [],
  ...file,
});
