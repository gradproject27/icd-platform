import type { ReactNode } from "react";
import { useParams } from "react-router";
import type { IncidentStatus } from "../api/contracts";
import { PageState } from "../components/PageState";
import { CopilotPanel } from "../incidents/CopilotPanel";
import { IncidentWorkspace, WorkspaceContext, type WorkspaceTab } from "../incidents/IncidentWorkspace";
import { useIncident } from "../incidents/useIncident";
import { ReviewPanel } from "../incidents/ReviewPanel";
import { WorkPanel } from "../incidents/WorkPanel";

const nothingMore = () => Promise.resolve(null);

export const IncidentWorkPage = () => <Tab tab="work" title="Work on incident">{(id, status) => <WorkPanel incidentId={id} status={status} />}</Tab>;
export const IncidentReviewPage = () => <Tab tab="review" title="Review of incident">{(id, status) => <ReviewPanel incidentId={id} status={status} />}</Tab>;
export const IncidentCopilotPage = () => <Tab tab="copilot" title="Copilot for incident">{(id) => <section className="panel card"><div className="panel__body"><CopilotPanel incidentId={id} /></div></section>}</Tab>;

function Tab({ tab, title, children }: { tab: WorkspaceTab; title: string; children: (incidentId: string, status: IncidentStatus) => ReactNode }) {
  const { incidentId = "" } = useParams();
  const { load, retry } = useIncident(incidentId, nothingMore);
  const status = load.kind === "ready" ? (load.summary.incident.status ?? "new") : null;
  return (
    <IncidentWorkspace incidentId={incidentId} title={`${title} ${incidentId}`} current={tab} status={status}>
      {load.kind === "loading" && <PageState kind="loading" message="Loading incident…" />}
      {load.kind === "not_found" && <PageState kind="error" message={`Incident ${incidentId} was not found.`} />}
      {load.kind === "error" && <PageState kind="error" message={load.message} onRetry={retry} />}
      {load.kind === "ready" && status && (
        <>
          <WorkspaceContext summary={load.summary} stub={load.stub} />
          {children(incidentId, status)}
        </>
      )}
    </IncidentWorkspace>
  );
}
