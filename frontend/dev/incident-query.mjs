// GET /incidents and GET /incident-counts over a list in memory, with the rules of the real API
// (backend/app/api/incidents.py). DEV AND TEST ONLY: used by the stub server and by the tests.

const STATUSES = ["new", "under_analysis", "awaiting_human_decision", "response_in_progress", "escalated", "resolved", "closed"];
const ANALYSES = ["not_started", "in_progress", "succeeded", "failed"];
const LEVELS = ["high", "medium", "low", "none"];

const statusOf = ({ incident }) => incident.status ?? "new";
const isOpen = (item) => !["resolved", "closed"].includes(statusOf(item));
const levelOf = ({ incident }) => incident.risk?.level ?? "none";

function compareBy(sort) {
  const descending = sort.startsWith("-");
  const field = sort.replace("-", "");
  const valueOf = ({ incident }) =>
    field === "risk_score" ? (incident.risk?.score ?? null) : Date.parse(incident[field]);
  return (a, b) => {
    const [x, y] = [valueOf(a), valueOf(b)];
    if (x !== y) {
      // Not scored goes last in both directions.
      if (x === null || y === null) return x === null ? 1 : -1;
      return descending ? y - x : x - y;
    }
    return a.incident.incident_id.localeCompare(b.incident.incident_id);
  };
}

export function pageOfIncidents(items, query) {
  const [statuses, levels] = [query.getAll("status"), query.getAll("risk_level")];
  const text = (query.get("q") ?? "").trim().toLowerCase();
  const wanted = (name, fallback) => (query.getAll(name).length > 0 ? query.getAll(name) : fallback);
  const verdicts = wanted("verdict", null);
  const analyses = wanted("analysis_status", null);
  // "mine" is somebody the stub knows nothing about, so it lists every owned incident.
  const owner = query.get("owner");
  const openOnly = query.get("open_only") === "true";
  const limit = Number(query.get("limit") ?? 1000);
  const offset = Number(query.get("offset") ?? 0);
  const found = items
    .filter((item) => statuses.length === 0 || statuses.includes(statusOf(item)))
    .filter((item) => levels.length === 0 || levels.includes(levelOf(item)))
    .filter(({ verdict }) => verdicts === null || verdicts.includes(verdict))
    .filter(({ incident }) => analyses === null || analyses.includes(incident.analysis_status ?? "not_started"))
    .filter(({ assignee }) => !owner || (owner === "nobody" ? !assignee : Boolean(assignee)))
    .filter((item) => !openOnly || isOpen(item))
    .filter(
      ({ incident }) =>
        incident.incident_id.toLowerCase().includes(text) || (incident.incident_type ?? "").toLowerCase().includes(text),
    )
    .sort(compareBy(query.get("sort") ?? "-first_event_at"));
  return { items: found.slice(offset, offset + limit), total: found.length, limit, offset };
}

function tally(values, start = []) {
  const counts = Object.fromEntries(start.map((key) => [key, 0]));
  for (const value of values) if (value) counts[value] = (counts[value] ?? 0) + 1;
  return counts;
}

export function countIncidents(items) {
  const hours = tally(items.map(({ incident }) => `${new Date(incident.first_event_at).toISOString().slice(0, 13)}:00:00Z`));
  return {
    total: items.length,
    by_status: tally(items.map(statusOf), STATUSES),
    by_risk_level: tally(items.map(levelOf), LEVELS),
    by_analysis_status: tally(items.map(({ incident }) => incident.analysis_status ?? "not_started"), ANALYSES),
    by_verdict: tally(items.map(({ verdict }) => verdict)),
    // The stub has no alerts.
    alerts_by_severity: {},
    unassigned_open: items.filter((item) => isOpen(item) && !item.assignee).length,
    by_hour: Object.keys(hours).sort().map((hour) => ({ hour, count: hours[hour] })),
    risk_config_versions: tally(items.map(({ incident }) => incident.risk?.config_version)),
    correlation_config_versions: tally(items.map(({ incident }) => incident.correlation_config_version)),
  };
}
