import type {
  AcceptanceDecision,
  AccessReview,
  AccessReviewInput,
  AdviceList,
  AttackGraph,
  CampaignList,
  CaseWork,
  Compliance,
  ConnectorCreated,
  ConnectorInput,
  ConnectorList,
  CopilotThread,
  Coverage,
  Digest,
  EventFacets,
  EventSearch,
  ExpectedActivityInput,
  ExpectedActivityList,
  FileChangePage,
  HandoverList,
  IncidentKnowledge,
  Indicator,
  IndicatorImport,
  IndicatorInput,
  IndicatorPage,
  InsightFigures,
  OperationsFigures,
  Playbook,
  PlaybookInput,
  PlaybookList,
  Risk,
  RiskClosure,
  RiskInput,
  RiskRegister,
  RuleQualityList,
  RuleStates,
  RuleTrial,
  SavedView,
  SavedViewList,
  SearchResults,
  Setup,
  SlaReport,
  SlaTarget,
  TeamFigures,
  TreatmentInput,
  TrialResult,
  VulnerabilityChange,
  VulnerabilityImport,
  VulnerabilityInput,
  VulnerabilityPage,
  Verification,
} from "./c1";
import { request } from "./client";

// The console around the incidents (backend/app/soc): one function per route. The server checks
// the role of every request and records every change.

type Signal = AbortSignal | undefined;
type Params = Record<string, string | number | boolean | null | undefined>;

/** Figures and searches read many rows; an import checks a whole file. */
const SLOW_MS = 30_000;

function path(base: string, params: Params = {}): string {
  const query = new URLSearchParams();
  for (const [name, value] of Object.entries(params)) {
    if (value !== null && value !== undefined && value !== "") query.set(name, String(value));
  }
  const text = query.toString();
  return text ? `${base}?${text}` : base;
}
export const read = <T>(base: string, params: Params, signal: Signal) => request<T>(path(base, params), { signal, timeoutMs: SLOW_MS });
export const send = <T>(method: "POST" | "PUT" | "PATCH" | "DELETE", url: string, body?: unknown) =>
  request<T>(url, {
    method,
    timeoutMs: SLOW_MS,
    ...(body === undefined ? {} : { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
  });
function upload<T>(url: string, file: File) {
  const form = new FormData();
  form.append("file", file);
  return request<T>(url, { method: "POST", body: form, timeoutMs: 60_000 });
}
const id = encodeURIComponent;

export type Page = { limit: number; offset: number };
export type Window = { hours: number | null };

export const searchAll = (q: string, signal?: Signal) => read<SearchResults>("/search", { q }, signal);

// Hunt
export type EventQuery = Window & { q: string; dataset_id?: string | null };
export const searchEvents = (query: EventQuery & Page, signal?: Signal) => read<EventSearch>("/events/search", query, signal);
export const getFacets = (query: EventQuery, signal?: Signal) => read<EventFacets>("/events/facets", query, signal);

export const getViews = (page: SavedView["page"], signal?: Signal) => read<SavedViewList>("/saved-views", { page }, signal);
export const saveView = (view: Pick<SavedView, "page" | "name" | "query" | "shared">) => send<SavedViewList>("POST", "/saved-views", view);
export const removeView = (viewId: number) => send<SavedViewList>("DELETE", `/saved-views/${viewId}`);

// Detection
export const getRuleStates = (signal?: Signal) => read<RuleStates>("/detection/rule-states", {}, signal);
export const switchRule = (ruleId: string, enabled: boolean, reason: string) =>
  send<RuleStates>("PUT", `/detection/rules/${id(ruleId)}/state`, { enabled, reason });
export const getQuality = (window: Window, signal?: Signal) => read<RuleQualityList>("/detection/quality", window, signal);
export const getCoverage = (window: Window, signal?: Signal) => read<Coverage>("/detection/coverage", window, signal);
export const tryRule = (trial: RuleTrial) => send<TrialResult>("POST", "/detection/evaluate", trial);
export const getExpected = (signal?: Signal) => read<ExpectedActivityList>("/expected-activity", {}, signal);
export const addExpected = (entry: ExpectedActivityInput) => send<ExpectedActivityList>("POST", "/expected-activity", entry);
export const endExpected = (entryId: number) => send<ExpectedActivityList>("POST", `/expected-activity/${entryId}/end`);

// Intelligence
export type Purpose = Indicator["purpose"];
export const listIndicators = (query: Page & { purpose: Purpose; kind?: string | null; q?: string; active_only?: boolean }, signal?: Signal) =>
  read<IndicatorPage>("/indicators", query, signal);
export const addIndicator = (body: IndicatorInput) => send<Indicator>("POST", "/indicators", body);
export const switchIndicator = (indicatorId: number, active: boolean) => send<Indicator>("PATCH", `/indicators/${indicatorId}`, { active });
export const importIndicators = (file: File, source: string, dryRun: boolean) =>
  upload<IndicatorImport>(path("/indicators/import", { source, dry_run: dryRun }), file);
export const getKnowledge = (incidentId: string, signal?: Signal) => read<IncidentKnowledge>(`/incidents/${id(incidentId)}/context`, {}, signal);
export const getGraph = (query: Window & { open_only: boolean }, signal?: Signal) => read<AttackGraph>("/attack-graph", query, signal);
export const getCampaigns = (window: Window, signal?: Signal) => read<CampaignList>("/campaigns", window, signal);
export const getAdvice = (signal?: Signal) => read<AdviceList>("/advice", {}, signal);
export const listFileChanges = (query: Page & Window & { q: string }, signal?: Signal) => read<FileChangePage>("/file-changes", query, signal);

export const listVulnerabilities = (query: Page & { status?: string | null; severity?: string | null; verified?: string | null; q?: string }, signal?: Signal) =>
  read<VulnerabilityPage>("/vulnerabilities", query, signal);
export const addVulnerability = (body: VulnerabilityInput) => send<unknown>("POST", "/vulnerabilities", body);
export const changeVulnerability = (vulnerabilityId: number, body: VulnerabilityChange) =>
  send<unknown>("PUT", `/vulnerabilities/${vulnerabilityId}`, body);
export const verifyVulnerability = (vulnerabilityId: number, body: Verification) =>
  send<unknown>("PUT", `/vulnerabilities/${vulnerabilityId}/verification`, body);
export const importVulnerabilities = (file: File, source: string, dryRun: boolean) =>
  upload<VulnerabilityImport>(path("/vulnerabilities/import", { source, dry_run: dryRun }), file);

// The risk register
export const listRisks = (query: { state?: string | null; incident_id?: string; limit?: number; offset?: number }, signal?: Signal) =>
  read<RiskRegister>("/risk-register", query, signal);
export const addRisk = (body: RiskInput) => send<Risk>("POST", "/risk-register", body);
export const chooseTreatment = (riskId: number, body: TreatmentInput) => send<Risk>("POST", `/risk-register/${riskId}/treatments`, body);
export const decideAcceptance = (riskId: number, body: AcceptanceDecision) => send<Risk>("POST", `/risk-register/${riskId}/acceptance`, body);
export const closeRisk = (riskId: number, body: RiskClosure) => send<Risk>("POST", `/risk-register/${riskId}/closure`, body);

// Work on an incident
const work = (incidentId: string, rest: string) => `/incidents/${id(incidentId)}/${rest}`;
export const getWork = (incidentId: string, signal?: Signal) => read<CaseWork>(work(incidentId, "work"), {}, signal);
export const addTask = (incidentId: string, title: string) => send<CaseWork>("POST", work(incidentId, "tasks"), { title });
export const changeTask = (incidentId: string, taskId: number, state: "open" | "done" | "skipped", note: string | null) =>
  send<CaseWork>("PUT", work(incidentId, `tasks/${taskId}`), { state, note });
export const addDeadline = (incidentId: string, body: { name: string; starts_at: string; hours: number }) =>
  send<CaseWork>("POST", work(incidentId, "deadlines"), body);
export const meetDeadline = (incidentId: string, deadlineId: number) => send<CaseWork>("POST", work(incidentId, `deadlines/${deadlineId}/met`));
export const startPlaybook = (incidentId: string, playbookId: string) =>
  send<CaseWork>("POST", work(incidentId, "playbooks"), { playbook_id: playbookId });
export const getCopilot = (incidentId: string, signal?: Signal) => read<CopilotThread>(work(incidentId, "copilot"), {}, signal);
export const askCopilot = (incidentId: string, question: string) => send<CopilotThread>("POST", work(incidentId, "copilot"), { question });

export const listPlaybooks = (signal?: Signal, incidentId?: string) => read<PlaybookList>("/playbooks", { incident_id: incidentId }, signal);
export const createPlaybook = (body: PlaybookInput) => send<Playbook>("POST", "/playbooks", body);
export const updatePlaybook = (playbookId: string, version: number, body: PlaybookInput) =>
  send<Playbook>("PUT", `/playbooks/${id(playbookId)}`, { ...body, version });

export const getShifts = (signal?: Signal) => read<HandoverList>("/shifts", {}, signal);
export const handOver = (body: { starts_at: string; ends_at: string; summary: string }) => send<HandoverList>("POST", "/shifts", body);

// Figures
export const getOperations = (window: Window, signal?: Signal) => read<OperationsFigures>("/metrics/operations", window, signal);
export const getInsights = (window: Window, signal?: Signal) => read<InsightFigures>("/metrics/insights", window, signal);
export const getTeam = (window: Window, signal?: Signal) => read<TeamFigures>("/metrics/team", window, signal);
export const getSla = (window: Window, signal?: Signal) => read<SlaReport>("/sla", window, signal);
export const setSlaTarget = (target: SlaTarget) => send<SlaReport>("PUT", "/sla/targets", { items: [target] });
export const getDigest = (days: number, signal?: Signal) => read<Digest>("/reports/digest", { days }, signal);

// Platform
export const listConnectors = (signal?: Signal) => read<ConnectorList>("/connectors", {}, signal);
export const createConnector = (body: ConnectorInput) => send<ConnectorCreated>("POST", "/connectors", body);
export const switchConnector = (connectorId: string, enabled: boolean) => send<unknown>("PATCH", `/connectors/${id(connectorId)}`, { enabled });
export const renewToken = (connectorId: string) => send<ConnectorCreated>("POST", `/connectors/${id(connectorId)}/token`);
export const testConnector = (connectorId: string) => send<unknown>("POST", `/connectors/${id(connectorId)}/test`);
export const getSetup = (signal?: Signal) => read<Setup>("/setup", {}, signal);
export const getCompliance = (signal?: Signal) => read<Compliance>("/compliance", {}, signal);
export const getAccessReview = (signal?: Signal) => read<AccessReview>("/access-review", {}, signal);
export const recordReview = (body: AccessReviewInput) => send<AccessReview>("POST", "/access-review", body);
