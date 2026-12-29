import type {
  AlertDetail,
  AlertList,
  CaseFile,
  CaseOwners,
  ExportCheck,
  IncidentSummary,
  RelatedIncidents,
  ReportExport,
  ResponseActionList,
  ResponsePreview,
  RiskAfterResponse,
  RuleCatalogue,
  Severity,
  Verdict,
} from "./c1";
import { request } from "./client";
import type { ContainmentList } from "./proposed";

// Alerts, case work, the response center and the incident report (contracts 1.6). Reads take a
// signal; every write is checked by the server against the role of the session.

const send = (method: "POST" | "PUT", body?: unknown): RequestInit => ({
  method,
  ...(body === undefined ? {} : { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
});
const incident = (id: string, rest: string) => `/incidents/${encodeURIComponent(id)}/${rest}`;

export interface AlertQuery {
  severity?: Severity | null;
  source?: string | null;
  ruleId?: string | null;
  incidentId?: string;
  technique?: string | null;
  /** Leave out, or show only, what the team has explained. */
  expected?: "yes" | "no" | null;
  hours?: number | null;
  q?: string;
  sort?: "newest" | "severity";
  limit: number;
  offset?: number;
}

export function listAlerts(query: AlertQuery, signal?: AbortSignal): Promise<AlertList> {
  const params = new URLSearchParams({ limit: String(query.limit), offset: String(query.offset ?? 0) });
  const optional = {
    severity: query.severity,
    source: query.source,
    rule_id: query.ruleId,
    incident_id: query.incidentId,
    technique: query.technique,
    expected: query.expected,
    hours: query.hours,
    q: query.q,
    sort: query.sort,
  };
  Object.entries(optional).forEach(([name, value]) => value && params.set(name, String(value)));
  return request<AlertList>(`/alerts?${params}`, { signal });
}

export const getAlert = (alertId: string, signal?: AbortSignal) =>
  request<AlertDetail>(`/alerts/${encodeURIComponent(alertId)}`, { signal });

export const getRules = (signal?: AbortSignal) => request<RuleCatalogue>("/detection/rules", { signal });

export const getCase = (id: string, signal?: AbortSignal) => request<CaseFile>(incident(id, "case"), { signal });
export const getCaseOwners = (signal?: AbortSignal) => request<CaseOwners>("/case-owners", { signal });

/** `expected` is the owner the page shows; the server refuses when it changed since. */
export const assignCase = (id: string, assignee: string | null, expected: string | null) =>
  request<CaseFile>(incident(id, "case/assignee"), send("PUT", { assignee, expected }));
export const addNote = (id: string, body: string) => request<CaseFile>(incident(id, "case/notes"), send("POST", { body }));
export const recordVerdict = (id: string, verdict: Verdict, reason: string) =>
  request<CaseFile>(incident(id, "case/verdict"), send("PUT", { verdict, reason }));
export const reopenIncident = (id: string, comment: string) =>
  request<IncidentSummary>(incident(id, "reopen"), send("POST", { comment }));

export const getRelated = (id: string, signal?: AbortSignal) =>
  request<RelatedIncidents>(incident(id, "related"), { signal });
export const getPreview = (id: string, signal?: AbortSignal) =>
  request<ResponsePreview>(incident(id, "response-preview"), { signal });

/** Creates the report file. The export itself becomes an audit record. */
export const exportReport = (id: string) => request<ReportExport>(incident(id, "report-export"), send("POST"));
export const checkExport = (sha256: string) => request<ExportCheck>(`/audit/exports/${encodeURIComponent(sha256)}`);

export const listActions = (
  { state, limit, offset = 0 }: { state?: string | null; limit: number; offset?: number },
  signal?: AbortSignal,
) => {
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (state) params.set("state", state);
  return request<ResponseActionList>(`/response-actions?${params}`, { signal });
};
export const listBlocks = (status: "active" | "reverted", signal?: AbortSignal) =>
  request<ContainmentList>(`/containments?status=${status}`, { signal });

export const getRiskAfterResponse = (incidentId: string, signal?: AbortSignal) =>
  request<RiskAfterResponse>(incident(incidentId, "risk-after-response"), { signal });
