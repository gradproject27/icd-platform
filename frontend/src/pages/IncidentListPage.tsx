import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import type { IncidentStatus, RiskLevel } from "../api/contracts";
import { ApiError } from "../api/errors";
import { listIncidents } from "../api/incidents";
import type { IncidentSummary } from "../api/proposed";
import { DetectedBy } from "../components/AlertChips";
import { DataTable, type DataTableColumn } from "../components/DataTable";
import { PageHeader } from "../components/Page";
import { PageState } from "../components/PageState";
import { Pager } from "../components/Pager";
import { RelativeAbsoluteTime } from "../components/RelativeAbsoluteTime";
import { RiskChip } from "../components/RiskChip";
import { SavedViews } from "../components/SavedViews";
import { StatusChip } from "../components/StatusChip";
import { formatLocalDateTime } from "../countdown/clock";
import { entitiesText, STUB_BANNER } from "../incidents/format";
import { ANALYSIS_STATUS_LABELS, INCIDENT_STATUS_LABELS, PAGE_LABELS, RISK_LEVEL_LABELS, SIMULATED_LABEL } from "../labels";
import { useTimeWindow } from "../shell/timeWindow";

// Incident list (wireframes.md 4.3). The server filters, sorts, counts and pages (P0-11, replacing
// decision D8); all of it lives in the URL query, so a refresh or a shared link keeps it.

const PAGE_SIZE = 50;

type LoadState =
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "ready"; items: IncidentSummary[]; total: number; stub: boolean };

type SortKey = "time" | "risk";
type SortDir = "asc" | "desc";
/** Risk filter values: a level, or "none" for incidents that are not scored. */
type LevelFilter = RiskLevel | "none";

const LEVEL_FILTERS: { value: LevelFilter; label: string }[] = [
  { value: "high", label: RISK_LEVEL_LABELS.high },
  { value: "medium", label: RISK_LEVEL_LABELS.medium },
  { value: "low", label: RISK_LEVEL_LABELS.low },
  { value: "none", label: "Not scored" },
];
const STATUSES = Object.keys(INCIDENT_STATUS_LABELS) as IncidentStatus[];

const isLevelFilter = (value: string | null): value is LevelFilter =>
  LEVEL_FILTERS.some((option) => option.value === value);
const isStatus = (value: string | null): value is IncidentStatus => STATUSES.includes(value as IncidentStatus);

export function IncidentListPage() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const [load, setLoad] = useState<LoadState>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);

  const levelParam = searchParams.get("level");
  const stateParam = searchParams.get("state");
  const level = isLevelFilter(levelParam) ? levelParam : null;
  const status = isStatus(stateParam) ? stateParam : null;
  const sortKey: SortKey = searchParams.get("sort") === "risk" ? "risk" : "time";
  const sortDir: SortDir = searchParams.get("dir") === "asc" ? "asc" : "desc";

  const { hours, label } = useTimeWindow();
  const view = new URLSearchParams(searchParams);
  view.delete("offset");
  const q = searchParams.get("q") ?? "";
  const offset = Math.max(0, Number(searchParams.get("offset")) || 0);

  useEffect(() => {
    const controller = new AbortController();
    const field = sortKey === "risk" ? "risk_score" : "first_event_at";
    listIncidents(
      {
        riskLevel: level,
        status: status ? [status] : [],
        q,
        hours,
        sort: sortDir === "desc" ? `-${field}` : field,
        limit: PAGE_SIZE,
        offset,
      },
      controller.signal,
    ).then(
      ({ data, stub }) => setLoad({ kind: "ready", items: data.items, total: data.total, stub }),
      (error: unknown) => {
        if (controller.signal.aborted) return;
        const reason = error instanceof ApiError ? error.message : "Unexpected error.";
        setLoad({ kind: "error", message: `Could not load incidents. ${reason}` });
      },
    );
    return () => controller.abort();
  }, [level, status, q, hours, sortKey, sortDir, offset, attempt]);

  const filtered = level !== null || status !== null || q !== "" || hours !== null;
  const rows = load.kind === "ready" ? load.items : [];

  /** Any change of filter or order starts at the first page again. */
  const setParam = (name: string, value: string | null) => {
    const next = new URLSearchParams(searchParams);
    if (value === null || value === "") next.delete(name);
    else next.set(name, value);
    if (name !== "offset") next.delete("offset");
    setSearchParams(next, { replace: true });
  };

  const sortBy = (key: SortKey) => {
    const next = new URLSearchParams(searchParams);
    const dir: SortDir = key === sortKey && sortDir === "desc" ? "asc" : "desc";
    if (key === "time") next.delete("sort");
    else next.set("sort", key);
    if (dir === "desc") next.delete("dir");
    else next.set("dir", dir);
    next.delete("offset");
    setSearchParams(next, { replace: true });
  };

  const clearFilters = () => {
    const next = new URLSearchParams(searchParams);
    ["level", "state", "q", "offset"].forEach((name) => next.delete(name));
    setSearchParams(next, { replace: true });
  };

  const ariaSort = (key: SortKey) => (sortKey === key ? (sortDir === "asc" ? "ascending" : "descending") : "none");
  const sortMark = (key: SortKey) => (sortKey === key ? (sortDir === "asc" ? " (ascending)" : " (descending)") : "");

  return (
    <section>
      <PageHeader title={PAGE_LABELS.incidents} actions={<Link className="button" to="/campaigns">Campaigns</Link>}>
        Related suspicious events, grouped and scored. {label}. Choose a column heading to change the order.
      </PageHeader>
      <SavedViews page="incidents" query={view.toString()} onOpen={(query) => setSearchParams(new URLSearchParams(query), { replace: true })} />

      {load.kind === "ready" && load.stub && (
        <p className="stub-banner" role="note">
          {STUB_BANNER}
        </p>
      )}

      {load.kind === "loading" && <PageState kind="loading" message="Loading incidents…" />}
      {load.kind === "error" && (
        <PageState
          kind="error"
          message={load.message}
          onRetry={() => {
            setLoad({ kind: "loading" });
            setAttempt((value) => value + 1);
          }}
        />
      )}
      {load.kind === "ready" && load.total === 0 && !filtered && (
        <>
          <PageState kind="empty" message="No incidents yet. Upload a log file to start." />
          <p>
            <Link to="/upload">Upload a log file</Link>
          </p>
        </>
      )}

      {load.kind === "ready" && (load.total > 0 || filtered) && (
        <>
          <div className="filters">
            <form
              role="search"
              aria-label="Find incidents"
              onSubmit={(event) => {
                event.preventDefault();
                setParam("q", String(new FormData(event.currentTarget).get("q") ?? "").trim());
              }}
            >
              <label>
                ID, type, host, IP or user <input key={q} name="q" type="search" defaultValue={q} />
              </label>{" "}
              <button type="submit">Find</button>
            </form>
            <label>
              Risk level{" "}
              <select value={level ?? ""} onChange={(event) => setParam("level", event.target.value)}>
                <option value="">All</option>
                {LEVEL_FILTERS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>
            <label>
              State{" "}
              <select value={status ?? ""} onChange={(event) => setParam("state", event.target.value)}>
                <option value="">All</option>
                {STATUSES.map((value) => (
                  <option key={value} value={value}>
                    {INCIDENT_STATUS_LABELS[value]}
                  </option>
                ))}
              </select>
            </label>
          </div>

          {rows.length === 0 ? (
            <div className="page-state page-state--empty" role="status">
              <p>No incidents match these filters.</p>
              <button type="button" onClick={clearFilters}>
                Clear filters
              </button>
            </div>
          ) : (
            <DataTable
              caption="Incidents"
              className="incident-table"
              columns={[
                {
                  key: "id",
                  header: "Incident ID",
                  renderCell: ({ incident }) => (
                    <Link className="mono" to={`/incidents/${encodeURIComponent(incident.incident_id)}`}>
                      {incident.incident_id}
                    </Link>
                  ),
                },
                {
                  key: "time",
                  header: (
                    <button type="button" className="sort-button" onClick={() => sortBy("time")}>
                      Time{sortMark("time")}
                    </button>
                  ),
                  ariaSort: ariaSort("time"),
                  renderCell: ({ incident }) => (
                    <RelativeAbsoluteTime
                      iso={incident.first_event_at}
                      absoluteTitle={`Last event: ${formatLocalDateTime(incident.last_event_at)}`}
                    />
                  ),
                },
                {
                  key: "entities",
                  header: "Entities",
                  cellTitle: ({ entities }) => entitiesText(entities).title,
                  renderCell: ({ entities }) => <span className="mono">{entitiesText(entities).text}</span>,
                },
                { key: "type", header: "Type", renderCell: ({ incident }) => incident.incident_type ?? "Not classified" },
                {
                  key: "risk",
                  header: (
                    <button type="button" className="sort-button" onClick={() => sortBy("risk")}>
                      Risk{sortMark("risk")}
                    </button>
                  ),
                  ariaSort: ariaSort("risk"),
                  renderCell: ({ incident }) => <RiskChip risk={incident.risk} />,
                },
                {
                  key: "state",
                  header: "State",
                  renderCell: ({ incident }) => {
                    const status = incident.status ?? "new";
                    return (
                      <>
                        <StatusChip status={status} />
                        {status === "awaiting_human_decision" && (
                          <Link className="status-chip__action" to={`/incidents/${encodeURIComponent(incident.incident_id)}/decision`} aria-label={`Decide on ${incident.incident_id} ${SIMULATED_LABEL}`}>
                            Decide {SIMULATED_LABEL}
                          </Link>
                        )}
                      </>
                    );
                  },
                },
                { key: "analysis", header: "Analysis", renderCell: ({ incident }) => ANALYSIS_STATUS_LABELS[incident.analysis_status ?? "not_started"] },
                { key: "found", header: "Found by", renderCell: ({ detected_by: by }) => <DetectedBy by={by} /> },
                { key: "owner", header: "Owner", renderCell: ({ assignee }) => assignee ?? <span className="muted">Nobody</span> },
              ] satisfies DataTableColumn<IncidentSummary>[]}
              rows={rows}
              rowKey={({ incident }) => incident.incident_id}
              rowLabel={({ incident }) => incident.incident_id}
              onRowActivate={({ incident }) => navigate(`/incidents/${encodeURIComponent(incident.incident_id)}`)}
            />
          )}
          <Pager
            total={load.total}
            limit={PAGE_SIZE}
            offset={offset}
            what="incidents"
            onOffset={(value) => setParam("offset", value ? String(value) : null)}
          />
        </>
      )}
    </section>
  );
}
