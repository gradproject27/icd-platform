import { Link } from "react-router";
import { listIncidents } from "../api/incidents";
import { CopilotPanel } from "../incidents/CopilotPanel";
import { Empty, Loaded, PageHeader } from "../components/Page";
import { RiskChip } from "../components/RiskChip";
import { useLoad } from "../hooks/useLoad";
import { useUrlFilters } from "../hooks/useUrlFilters";
import { PAGE_LABELS } from "../labels";

/** The Copilot always talks about one incident, so the page is a choice of incident and its talk. */
export function CopilotPage() {
  const filters = useUrlFilters();
  const q = filters.get("q");
  const { load, reload } = useLoad((signal) => listIncidents({ q, sort: "-risk_score", limit: 30 }, signal), "the incidents", q);
  const asked = filters.get("incident");
  return (
    <section>
      <PageHeader title={PAGE_LABELS.copilot}>Ask about one incident. Every statement of an answer names the stored events it rests on.</PageHeader>
      <Loaded load={load} reload={reload} what="the incidents">
        {({ data }) => {
          const chosen = asked || data.items[0]?.incident.incident_id;
          return (
            <div className="copilot-layout">
              <aside className="copilot-layout__list" aria-label="Incidents">
                <form
                  role="search"
                  aria-label="Find an incident"
                  onSubmit={(event) => {
                    event.preventDefault();
                    filters.set("q", String(new FormData(event.currentTarget).get("q") ?? "").trim());
                  }}
                >
                  <input key={q} name="q" type="search" defaultValue={q} aria-label="ID, type, host, address or account" placeholder="Find an incident" />
                </form>
                <ul>
                  {data.items.map(({ incident }) => (
                    <li key={incident.incident_id}>
                      <button type="button" aria-pressed={incident.incident_id === chosen} onClick={() => filters.set("incident", incident.incident_id)}>
                        <strong>{incident.incident_type ?? "Not classified"}</strong>
                        <RiskChip risk={incident.risk} />
                        <span className="mono muted">{incident.incident_id}</span>
                      </button>
                    </li>
                  ))}
                </ul>
                {data.total > data.items.length && <p className="card__note">The {data.items.length} riskiest of {data.total}. Search to find another.</p>}
              </aside>
              {chosen ? (
                <section className="panel card copilot-layout__talk" aria-label={`Conversation about ${chosen}`}>
                  <header className="panel__header"><h2 className="mono">{chosen}</h2><Link to={`/incidents/${encodeURIComponent(chosen)}`}>Open the incident</Link></header>
                  <div className="panel__body"><CopilotPanel key={chosen} incidentId={chosen} /></div>
                </section>
              ) : (
                <Empty title={q ? "No incident matches" : "There is no incident to ask about"} />
              )}
            </div>
          );
        }}
      </Loaded>
    </section>
  );
}
