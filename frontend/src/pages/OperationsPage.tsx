import { Link } from "react-router";
import type { OperationsFigures } from "../api/c1";
import { getOperations } from "../api/console";
import { DataTable } from "../components/DataTable";
import { Card, Loaded, PageHeader, Stat, StatRow } from "../components/Page";
import { RelativeAbsoluteTime } from "../components/RelativeAbsoluteTime";
import { useLoad } from "../hooks/useLoad";
import { DATASET_LABELS, PAGE_LABELS } from "../labels";
import { useTimeWindow } from "../shell/timeWindow";
import { PipelineStages } from "../soc/PipelineStages";

export function OperationsPage() {
  const { hours, label } = useTimeWindow();
  const { load, reload } = useLoad((signal) => getOperations({ hours }, signal), "the figures", String(hours));
  return (
    <section>
      <PageHeader title={PAGE_LABELS.operations} actions={<button type="button" onClick={reload}>Refresh</button>}>
        Whether the pipeline is running, and what it is busy with. {label}.
      </PageHeader>
      <Loaded load={load} reload={reload} what="the figures">
        {(figures) => <Figures figures={figures} />}
      </Loaded>
    </section>
  );
}

function Figures({ figures }: { figures: OperationsFigures }) {
  return (
    <>
      <StatRow>
        <Stat label="Uploads" value={figures.uploads} note="Files and connector deliveries" />
        <Stat label="Events" value={figures.events} note="Stored records" tone="accent" />
        <Stat label="Suspicious events" value={figures.suspicious_events} note="With a detection or a dataset label" />
        <Stat label="Alerts" value={figures.alerts} note="Raised" to="/alerts" />
        <Stat label="Incidents" value={figures.incidents} note="After correlation" to="/incidents" />
        <Stat label="Decided" value={figures.decided} note="By a person" tone="ok" />
      </StatRow>
      <Card title="Pipeline" note="Each stage is a queue of jobs in the database">
        <PipelineStages jobs={figures.jobs} />
      </Card>
      <Card title="Log sources" action={<Link to="/connectors">Connectors</Link>}>
        {figures.sources.length === 0 ? (
          <p className="muted">No logs arrived in this time range.</p>
        ) : (
          <DataTable
            caption="Log sources"
            rows={figures.sources}
            rowKey={(source) => source.dataset_id}
            columns={[
              { key: "source", header: "Source", rowHeader: true, renderCell: (source) => DATASET_LABELS[source.dataset_id] },
              { key: "uploads", header: "Uploads", renderCell: (source) => <span className="num">{source.uploads}</span> },
              { key: "events", header: "Events", renderCell: (source) => <span className="num">{source.events}</span> },
              { key: "last", header: "Last received", renderCell: (source) => <RelativeAbsoluteTime iso={source.last_upload_at} /> },
              { key: "event", header: "Newest event", renderCell: (source) => (source.last_event_at ? <RelativeAbsoluteTime iso={source.last_event_at} /> : "—") },
            ]}
          />
        )}
      </Card>
      <div className="card-grid">
        <Card title="Records that were not accepted">
          <Reasons items={figures.rejected} none="Every record was accepted." />
        </Card>
        <Card title="Failed jobs">
          <Reasons items={figures.failures} none="No job failed." />
        </Card>
        <Card title="Who wrote the analysis reports" action={<Link to="/ai-analysis">AI Analysis</Link>}>
          {figures.models.length === 0 ? (
            <p className="muted">No report was written in this time range.</p>
          ) : (
            <ul className="pairs">
              {figures.models.map((model) => (
                <li key={`${model.model_id}|${model.generated_by}`}>
                  <span>{model.model_id ?? "No model"} <span className="muted">({model.generated_by})</span></span>
                  <strong>{model.reports}</strong>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  );
}

function Reasons({ items, none }: { items: OperationsFigures["failures"]; none: string }) {
  if (items.length === 0) return <p className="muted">{none}</p>;
  return (
    <ul className="pairs">
      {items.map(({ reason, count }) => (
        <li key={reason}>
          <span>{reason.replaceAll("_", " ")}</span>
          <strong>{count}</strong>
        </li>
      ))}
    </ul>
  );
}
