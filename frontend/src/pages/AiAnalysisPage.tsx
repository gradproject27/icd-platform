import { Link } from "react-router";
import type { IncidentSummary } from "../api/c1";
import type { AnalysisStatus } from "../api/contracts";
import { getIncidentCounts, listIncidents } from "../api/incidents";
import { DataTable, type DataTableColumn } from "../components/DataTable";
import { PageHeader } from "../components/Page";
import { PageState } from "../components/PageState";
import { Pager } from "../components/Pager";
import { RiskChip } from "../components/RiskChip";
import { StatusChip } from "../components/StatusChip";
import { useLoad } from "../hooks/useLoad";
import { oneOf, useUrlFilters } from "../hooks/useUrlFilters";
import { ANALYSIS_STATUS_LABELS, SCENARIO_LABELS, PAGE_LABELS } from "../labels";

// Where the AI analysis of each incident stands. A failed one never blocks a person: the evidence,
// the risk and the decision do not need the model.

const PAGE_SIZE = 50;
const STATUSES = Object.keys(ANALYSIS_STATUS_LABELS) as AnalysisStatus[];

export function AiAnalysisPage() {
  const filters = useUrlFilters();
  const status = oneOf(filters.get("status"), STATUSES);
  const counts = useLoad(getIncidentCounts, "the totals");
  const { load, reload } = useLoad(
    (signal) => listIncidents({ analysisStatus: status, sort: "-risk_score", limit: PAGE_SIZE, offset: filters.offset }, signal),
    "the analyses",
    `${status}|${filters.offset}`,
  );
  const by = counts.load.kind === "ready" ? counts.load.data.data.by_analysis_status : null;

  return (
    <section>
      <PageHeader title={PAGE_LABELS.aiAnalysis}>
        The model explains the evidence of an incident and cites the events it relies on. It never sets the risk score,
        approves a response or closes an incident.
      </PageHeader>
      {by && (
        <div className="kpi-row">
          {STATUSES.map((value) => (
            <Link key={value} className="kpi" to={`/ai-analysis?status=${value}`}>
              <span className="kpi__label">{ANALYSIS_STATUS_LABELS[value]}</span> <span className="kpi__value">{by[value] ?? 0}</span>
            </Link>
          ))}
        </div>
      )}
      {counts.load.kind === "error" && <PageState kind="error" message={counts.load.message} onRetry={counts.reload} />}
      {status && (
        <p>
          Only: {ANALYSIS_STATUS_LABELS[status]}.{" "}
          <button type="button" onClick={() => filters.set("status", null)}>
            Show all
          </button>
        </p>
      )}
      {load.kind === "loading" && <PageState kind="loading" message="Loading the analyses…" />}
      {load.kind === "error" && <PageState kind="error" message={load.message} onRetry={reload} />}
      {load.kind === "ready" && load.data.data.items.length === 0 && (
        <PageState kind="empty" message={status ? "No incident is in this state." : "No incidents yet, so nothing was analysed."} />
      )}
      {load.kind === "ready" && load.data.data.items.length > 0 && (
        <>
          <DataTable
            caption="AI analyses"
            rows={load.data.data.items}
            rowKey={({ incident }) => incident.incident_id}
            columns={
              [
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
                { key: "risk", header: "Risk (rules)", renderCell: ({ incident }) => <RiskChip risk={incident.risk} /> },
                {
                  key: "analysis",
                  header: "Analysis",
                  renderCell: ({ incident }) => {
                    const attempts = incident.analysis_attempts ?? 0;
                    return (
                      <>
                        {ANALYSIS_STATUS_LABELS[incident.analysis_status ?? "not_started"]}
                        {incident.analysis_status === "failed" && incident.status === "under_analysis" && (
                          <span className="muted">, will be tried again</span>
                        )}
                        {attempts > 1 && <span className="muted"> after {attempts} attempts</span>}
                      </>
                    );
                  },
                },
                {
                  key: "confidence",
                  header: "Evidence confidence",
                  renderCell: ({ incident }) =>
                    incident.confidence === null || incident.confidence === undefined
                      ? "Not available"
                      : `${Math.round(incident.confidence * 100)}%`,
                },
                {
                  key: "recommended",
                  header: "Recommended (advice)",
                  renderCell: ({ recommended_scenario_id: id }) => (id ? `${id}: ${SCENARIO_LABELS[id]} [SIMULATED]` : "No matching scenario"),
                },
                { key: "state", header: "Incident state", renderCell: ({ incident }) => <StatusChip status={incident.status ?? "new"} /> },
                {
                  key: "report",
                  header: "Report",
                  renderCell: ({ incident }) => (
                    <Link to={`/incidents/${encodeURIComponent(incident.incident_id)}/report`} aria-label={`AI report of ${incident.incident_id}`}>
                      {incident.latest_report_id ? "Read" : "See why there is none"}
                    </Link>
                  ),
                },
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
