import { Link } from "react-router";
import { getRelated } from "../api/soc";
import { PageState } from "../components/PageState";
import { RiskChip } from "../components/RiskChip";
import { useLoad } from "../hooks/useLoad";
import { INCIDENT_STATUS_LABELS } from "../labels";

/** Other incidents with the same host, account or address, also from other log files. */
export function RelatedIncidents({ incidentId }: { incidentId: string }) {
  const { load, reload } = useLoad((signal) => getRelated(incidentId, signal), "the related incidents", incidentId);
  return (
    <section className="box" aria-labelledby="related-heading">
      <h2 id="related-heading">Related incidents</h2>
      {load.kind === "loading" && <PageState kind="loading" message="Looking for related incidents…" />}
      {load.kind === "error" && <PageState kind="error" message={load.message} onRetry={reload} />}
      {load.kind === "ready" && load.data.items.length === 0 && (
        <p className="muted">No other incident shares a host, account or source address.</p>
      )}
      {load.kind === "ready" && load.data.items.length > 0 && (
        <ul className="related">
          {load.data.items.map(({ summary: { incident }, shared }) => (
            <li key={incident.incident_id}>
              <Link className="mono" to={`/incidents/${encodeURIComponent(incident.incident_id)}`}>
                {incident.incident_id}
              </Link>{" "}
              <RiskChip risk={incident.risk} />
              <span className="cell-note">
                {incident.incident_type ?? "Not classified"}, {INCIDENT_STATUS_LABELS[incident.status ?? "new"]}. In common:{" "}
                <span className="mono">{shared.join(", ")}</span>
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
