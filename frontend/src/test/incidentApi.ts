import { countIncidents, pageOfIncidents } from "../../dev/incident-query.mjs";
import type { IncidentSummary } from "../api/proposed";
import { jsonResponse } from "./fetch";

/** Answers GET /incidents (any query) and GET /incident-counts from a list, or null for other paths. */
export function answerIncidents(url: unknown, items: IncidentSummary[], headers: Record<string, string> = {}): Response | null {
  const { pathname, searchParams } = new URL(String(url), "http://icd.test");
  const body =
    pathname === "/api/incidents"
      ? pageOfIncidents(items, searchParams)
      : pathname === "/api/incident-counts"
        ? countIncidents(items)
        : null;
  if (body === null) return null;
  const answer = jsonResponse(body);
  Object.entries(headers).forEach(([name, value]) => answer.headers.set(name, value));
  return answer;
}

/** The path without its query, to match a mocked call. */
export const pathOf = (url: unknown) => new URL(String(url), "http://icd.test").pathname;
