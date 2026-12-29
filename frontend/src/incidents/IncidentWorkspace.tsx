import { useId, type ReactNode } from "react";
import { Link } from "react-router";
import type { IncidentStatus } from "../api/contracts";
import type { IncidentSummary } from "../api/proposed";
import { INCIDENT_DETAILS_TAB_LABEL, INCIDENT_SUBPAGE_LABELS, SIMULATED_LABEL } from "../labels";
import { STUB_BANNER } from "./format";
import { Continuation } from "./Continuation";
import { IncidentHeader } from "./IncidentHeader";

// The investigation workspace (SOC UI phase 5): the incident detail page and its sub-pages share
// one title, one row of tabs and one context strip, so moving between the evidence, the AI report,
// the explanation, the graph and the audit trail keeps the incident in view. The routes and deep
// links are the same as before; each tab is an ordinary link to its own page.

export type WorkspaceTab = "detail" | "report" | "explanation" | "work" | "copilot" | "graph" | "audit" | "case-report";

const TABS: { tab: WorkspaceTab; path: string; label: string }[] = [
  { tab: "detail", path: "", label: INCIDENT_DETAILS_TAB_LABEL },
  { tab: "report", path: "/report", label: INCIDENT_SUBPAGE_LABELS.report },
  { tab: "explanation", path: "/explanation", label: INCIDENT_SUBPAGE_LABELS.explanation },
  { tab: "work", path: "/work", label: INCIDENT_SUBPAGE_LABELS.work },
  { tab: "copilot", path: "/copilot", label: INCIDENT_SUBPAGE_LABELS.copilot },
  { tab: "graph", path: "/graph", label: INCIDENT_SUBPAGE_LABELS.graph },
  { tab: "audit", path: "/audit", label: INCIDENT_SUBPAGE_LABELS.audit },
  { tab: "case-report", path: "/case-report", label: INCIDENT_SUBPAGE_LABELS["case-report"] },
];

/** The states in which a human decision is open, so the workspace links to the decision page. */
const DECISION_STATES = new Set<IncidentStatus>(["awaiting_human_decision", "escalated"]);

interface WorkspaceProps {
  incidentId: string;
  /** The page's h1, unchanged from before the workspace (tests and screen readers rely on it). */
  title: string;
  current: WorkspaceTab;
  /** The incident once it is read; until then the tabs show without the decision link. */
  status?: IncidentStatus | null;
  children: ReactNode;
}

export function IncidentWorkspace({ incidentId, title, current, status, children }: WorkspaceProps) {
  return (
    <section className="workspace">
      <header className="workspace__head">
        <h1 className="workspace__title">{title}</h1>
        <WorkspaceTabs incidentId={incidentId} current={current} status={status ?? null} />
      </header>
      <div className="workspace__body">{children}</div>
    </section>
  );
}

function WorkspaceTabs({ incidentId, current, status }: { incidentId: string; current: WorkspaceTab; status: IncidentStatus | null }) {
  const base = `/incidents/${encodeURIComponent(incidentId)}`;
  const badgeId = useId();
  const decisionOpen = status !== null && DECISION_STATES.has(status);
  return (
    <nav className="workspace-tabs" aria-label="Incident">
      <ul className="workspace-tabs__list">
        {TABS.map(({ tab, path, label }) => (
          <li key={tab}>
            <Link
              to={`${base}${path}`}
              className={tab === current ? "workspace-tabs__tab workspace-tabs__tab--current" : "workspace-tabs__tab"}
              aria-current={tab === current ? "page" : undefined}
            >
              {label}
            </Link>
          </li>
        ))}
      </ul>
      {decisionOpen && (
        <p className="workspace-tabs__action">
          <Link to={`${base}/decision`} className="workspace-tabs__decision" aria-describedby={badgeId}>
            {INCIDENT_SUBPAGE_LABELS.decision}
          </Link>{" "}
          <span id={badgeId} className="simulated-badge">
            {SIMULATED_LABEL}
          </span>
        </p>
      )}
    </nav>
  );
}

/** The incident's context: the stub warning when the data is not C3's, then the header strip. */
export function WorkspaceContext({ summary, stub }: { summary: IncidentSummary; stub: boolean }) {
  return (
    <>
      {stub && (
        <p className="stub-banner" role="note">
          {STUB_BANNER}
        </p>
      )}
      <IncidentHeader summary={summary} chips />
      <Continuation summary={summary} />
    </>
  );
}
