import type { IncidentCounts, IncidentList, IncidentSummary } from "../src/api/c1";

export function pageOfIncidents(items: IncidentSummary[], query: URLSearchParams): IncidentList;
export function countIncidents(items: IncidentSummary[]): IncidentCounts;
