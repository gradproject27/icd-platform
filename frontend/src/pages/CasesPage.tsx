import { useState } from "react";
import { Link, useNavigate } from "react-router";
import type { IncidentSummary } from "../api/c1";
import { listIncidents } from "../api/incidents";
import { assignCase } from "../api/soc";
import { can, useCurrentUser } from "../auth/useCurrentUser";
import { VerdictText } from "../components/AlertChips";
import { DataTable, type DataTableColumn } from "../components/DataTable";
import { SearchFilter } from "../components/Filters";
import { Chips, PageHeader } from "../components/Page";
import { PageState } from "../components/PageState";
import { Pager } from "../components/Pager";
import { RelativeAbsoluteTime } from "../components/RelativeAbsoluteTime";
import { RiskChip } from "../components/RiskChip";
import { SavedViews } from "../components/SavedViews";
import { StatusChip } from "../components/StatusChip";
import { PAGE_LABELS } from "../labels";
import { reasonOf, useLoad } from "../hooks/useLoad";
import { oneOf, useUrlFilters } from "../hooks/useUrlFilters";

// Whose work each incident is. The highest risk comes first, because that is what to take next.

const PAGE_SIZE = 50;
const VIEWS = {
  unassigned: { label: "Nobody's yet", query: { owner: "nobody", openOnly: true }, empty: "Every open incident has an owner." },
  mine: { label: "Mine", query: { owner: "mine", openOnly: true }, empty: "You own no open incident. Take one from the first list." },
  open: { label: "All open", query: { openOnly: true }, empty: "No incident is open." },
  finished: { label: "Finished", query: { status: ["resolved", "closed"] }, empty: "No incident is resolved or closed yet." },
} as const;
type View = keyof typeof VIEWS;

export function CasesPage() {
  const navigate = useNavigate();
  const current = useCurrentUser();
  const mayWork = can(current, "cases.work");
  const filters = useUrlFilters();
  const view: View = oneOf(filters.get("view"), Object.keys(VIEWS) as View[]) ?? "unassigned";
  const level = oneOf(filters.get("level"), ["high", "medium", "low", "none"] as const);
  const q = filters.get("q");
  const { load, reload } = useLoad(
    (signal) =>
      listIncidents(
        { ...VIEWS[view].query, status: view === "finished" ? ["resolved", "closed"] : [], riskLevel: level, q, sort: "-risk_score", limit: PAGE_SIZE, offset: filters.offset },
        signal,
      ),
    "the cases",
    `${view}|${level}|${q}|${filters.offset}`,
  );
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState<{ bad: boolean; text: string } | null>(null);

  const take = ({ incident, assignee }: IncidentSummary) => {
    if (current.kind !== "known") return;
    setBusy(incident.incident_id);
    assignCase(incident.incident_id, current.user, assignee)
      .then(
        () => setMessage({ bad: false, text: `${incident.incident_id} is yours.` }),
        (cause: unknown) => setMessage({ bad: true, text: `You did not get ${incident.incident_id}. ${reasonOf(cause)}` }),
      )
      .finally(() => {
        setBusy(null);
        reload();
      });
  };

  return (
    <section>
      <PageHeader title={PAGE_LABELS.cases}>Who works on which incident, and what it turned out to be. An incident becomes a case when somebody takes it.</PageHeader>
      <SavedViews page="cases" query={filters.query} onOpen={filters.open} />
      <nav className="workspace-tabs" aria-label="Cases">
        <ul className="workspace-tabs__list">
          {(Object.keys(VIEWS) as View[])
            .filter((key) => key !== "mine" || mayWork)
            .map((key) => (
              <li key={key}>
                <Link
                  to={`/cases?view=${key}`}
                  className={key === view ? "workspace-tabs__tab workspace-tabs__tab--current" : "workspace-tabs__tab"}
                  aria-current={key === view ? "page" : undefined}
                >
                  {VIEWS[key].label}
                </Link>
              </li>
            ))}
        </ul>
      </nav>
      <div className="toolbar">
        <SearchFilter name="Find cases" label="ID, type, host, IP or user" value={q} onSearch={(text) => filters.set("q", text)} />
        <Chips
          label="Risk level"
          value={level ?? ""}
          options={[["", "All levels"], ["high", "High"], ["medium", "Medium"], ["low", "Low"], ["none", "Not scored"]]}
          onChange={(value) => filters.set("level", value)}
        />
      </div>
      {message && (
        <p className={message.bad ? "form-error" : "note"} role={message.bad ? "alert" : "status"}>
          {message.text}
        </p>
      )}
      {load.kind === "loading" && <PageState kind="loading" message="Loading the cases…" />}
      {load.kind === "error" && <PageState kind="error" message={load.message} onRetry={reload} />}
      {load.kind === "ready" && load.data.data.items.length === 0 && <PageState kind="empty" message={q || level ? "No case matches these filters." : VIEWS[view].empty} />}
      {load.kind === "ready" && load.data.data.items.length > 0 && (
        <>
          <DataTable
            caption={`Cases: ${VIEWS[view].label}`}
            rows={load.data.data.items}
            rowKey={({ incident }) => incident.incident_id}
            onRowActivate={({ incident }) => navigate(`/incidents/${encodeURIComponent(incident.incident_id)}`)}
            columns={
              [
                { key: "risk", header: "Risk", renderCell: ({ incident }) => <RiskChip risk={incident.risk} /> },
                {
                  key: "incident",
                  header: "Incident",
                  rowHeader: true,
                  renderCell: ({ incident }) => (
                    <>
                      <Link className="mono" to={`/incidents/${encodeURIComponent(incident.incident_id)}`}>
                        {incident.incident_id}
                      </Link>
                      <div className="cell-note">{incident.incident_type ?? "Not classified"}</div>
                    </>
                  ),
                },
                { key: "state", header: "State", renderCell: ({ incident }) => <StatusChip status={incident.status ?? "new"} /> },
                {
                  key: "time",
                  header: "Last activity",
                  renderCell: ({ incident }) => <RelativeAbsoluteTime iso={incident.last_event_at} />,
                },
                { key: "owner", header: "Owner", renderCell: ({ assignee }) => assignee ?? <span className="muted">Nobody</span> },
                { key: "verdict", header: "Verdict", renderCell: ({ verdict }) => <VerdictText verdict={verdict} /> },
                ...(mayWork && view === "unassigned"
                  ? [
                      {
                        key: "take",
                        header: "Take it",
                        renderCell: (item: IncidentSummary) => (
                          <button
                            type="button"
                            disabled={busy !== null}
                            onClick={() => take(item)}
                            aria-label={`Assign ${item.incident.incident_id} to me`}
                          >
                            Assign to me
                          </button>
                        ),
                      },
                    ]
                  : []),
              ] satisfies DataTableColumn<IncidentSummary>[]
            }
          />
          <Pager
            total={load.data.data.total}
            limit={PAGE_SIZE}
            offset={filters.offset}
            what="incidents"
            onOffset={(value) => filters.set("offset", value ? String(value) : null)}
          />
        </>
      )}
    </section>
  );
}
