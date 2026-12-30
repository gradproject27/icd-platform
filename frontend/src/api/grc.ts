import type {
  AiModelInput,
  AiModels,
  BudgetPlan,
  ClauseLinkInput,
  ContractCheck,
  Governance,
  MappingDecision,
  MappingInput,
  Mappings,
  OptionInput,
  PolicyChange,
  PolicyList,
  RatingInput,
  RatingResults,
  RatingSheet,
  RecoverySites,
  RegulationList,
  RegulationText,
  RoundInput,
  RoundList,
  BreachFile,
  BreachInput,
  CsirtInput,
  CsirtRoles,
  GrcRecord,
  IncidentReview,
  ResponseRules,
  ResponseTimeReport,
  ReviewInput,
} from "./c1";
import { request } from "./client";
import { read, send, type Window } from "./console";

// After an incident and governance (backend/app/soc/breach.py, aftermath.py,
// ratings.py and backend/app/grc): one function per route.

type Signal = AbortSignal | undefined;
const of = (incidentId: string, rest: string) => `/incidents/${encodeURIComponent(incidentId)}/${rest}`;

export const getBreach = (incidentId: string, signal?: Signal) => read<BreachFile>(of(incidentId, "breach"), {}, signal);
export const confirmBreach = (incidentId: string, body: BreachInput) => send<BreachFile>("POST", of(incidentId, "breach"), body);
export const withdrawBreach = (incidentId: string, reason: string) => send<BreachFile>("POST", of(incidentId, "breach/withdrawal"), { reason });
export const getTeamRoles = (signal?: Signal) => read<CsirtRoles>("/csirt", {}, signal);
export const setTeamRole = (role: string, body: CsirtInput) => send<CsirtRoles>("PUT", `/csirt/${role}`, body);
export const getReview = (incidentId: string, signal?: Signal) => read<IncidentReview>(of(incidentId, "review"), {}, signal);
export const writeReview = (incidentId: string, body: ReviewInput) => send<IncidentReview>("PUT", of(incidentId, "review"), body);
export const approveReview = (incidentId: string, version: number) => send<IncidentReview>("POST", of(incidentId, "review/approval"), { version });
export const getGrcRecord = (incidentId: string) => read<GrcRecord>(of(incidentId, "grc-record"), {}, undefined);
export const getResponseTimes = (window: Window, signal?: Signal) => read<ResponseTimeReport>("/metrics/response-times", window, signal);
export const getResponseRules = (signal?: Signal) => read<ResponseRules>("/response-rules", {}, signal);

// Governance. A model ID can hold a slash, so it travels in the body.
export const getGovernance = (signal?: Signal) => read<Governance>("/governance", {}, signal);
export const linkClause = (body: ClauseLinkInput) => send<Governance>("POST", "/governance/links", body);
export const getMappings = (signal?: Signal) => read<Mappings>("/governance/mappings", {}, signal);
export const proposeMapping = (body: MappingInput) => send<Mappings>("POST", "/governance/mappings", body);
export const decideMapping = (body: MappingDecision) => send<Mappings>("POST", "/governance/mappings/decision", body);
export const getRegulations = (signal?: Signal) => read<RegulationList>("/governance/regulations", {}, signal);
export const getRegulation = (regulationId: number, signal?: Signal) => read<RegulationText>(`/governance/regulations/${regulationId}`, {}, signal);
export const addRegulation = (file: File, title: string, issuer: string) => {
  const form = new FormData();
  form.append("file", file);
  form.append("title", title);
  if (issuer) form.append("issuer", issuer);
  return request<RegulationText>("/governance/regulations", { method: "POST", body: form, timeoutMs: 60_000 });
};
export const reviewClauses = (regulationId: number, clauseIds: number[], confirm: boolean) =>
  send<RegulationText>("POST", `/governance/regulations/${regulationId}/review`, { clause_ids: clauseIds, confirm });
export const getPolicies = (signal?: Signal) => read<PolicyList>("/governance/policies", {}, signal);
export const draftPolicies = (control: string) => send<PolicyList>("POST", "/governance/policies", { control });
export const changePolicy = (policyId: number, body: PolicyChange) => send<PolicyList>("PUT", `/governance/policies/${policyId}`, body);
export const approvePolicy = (policyId: number, version: number) => send<PolicyList>("POST", `/governance/policies/${policyId}/approval`, { version });
export const getAiModels = (signal?: Signal) => read<AiModels>("/governance/ai-models", {}, signal);
export const describeAiModel = (body: AiModelInput) => send<AiModels>("PUT", "/governance/ai-models", body);
export const approveAiModel = (modelId: string, version: number) => send<AiModels>("POST", "/governance/ai-models/approval", { model_id: modelId, version });
export const getBudget = (budget: number, signal?: Signal) => read<BudgetPlan>("/governance/budget", { budget }, signal);
export const addOption = (body: OptionInput) => send<BudgetPlan>("POST", "/governance/options", body);
export const removeOption = (optionId: number) => send<BudgetPlan>("DELETE", `/governance/options/${optionId}`);
export const getRecoverySites = (limit: string, signal?: Signal) => read<RecoverySites>("/governance/recovery-sites", { limit }, signal);
export const checkContract = (text: string) => send<ContractCheck>("POST", "/governance/contract-check", { text });

// Blind ratings
export const getRounds = (signal?: Signal) => read<RoundList>("/rating-rounds", {}, signal);
export const startRound = (body: RoundInput) => send<RoundList>("POST", "/rating-rounds", body);
export const getSheet = (roundId: number, signal?: Signal) => read<RatingSheet>(`/rating-rounds/${roundId}`, {}, signal);
export const rateItem = (roundId: number, number: number, body: RatingInput) => send<RatingSheet>("PUT", `/rating-rounds/${roundId}/ratings/${number}`, body);
export const endRound = (roundId: number, action: "close" | "cancel") => send<RoundList>("POST", `/rating-rounds/${roundId}/end`, { action });
export const getRatingResults = (roundId: number, signal?: Signal) => read<RatingResults>(`/rating-rounds/${roundId}/results`, {}, signal);
