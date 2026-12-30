import type {
  BreachFile,
  BreachInput,
  CsirtInput,
  CsirtRoles,
  GrcRecord,
  IncidentReview,
  ResponseTimeReport,
  ReviewInput,
} from "./c1";
import { read, send, type Window } from "./console";

// After an incident and governance (backend/app/soc/breach.py, aftermath.py): one function per route.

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
