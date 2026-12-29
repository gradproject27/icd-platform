import { Link } from "react-router";
import { getKnowledge } from "../api/console";
import { AlertSeverity } from "../components/AlertChips";
import { Badge, Loaded } from "../components/Page";
import { useLoad } from "../hooks/useLoad";

/** What ICD's own lists know about the values of this incident. It changes no score. */
export function KnownContext({ incidentId }: { incidentId: string }) {
  const { load, reload } = useLoad((signal) => getKnowledge(incidentId, signal), "what is known", incidentId);
  return (
    <section className="box" aria-labelledby="known-heading">
      <h2 id="known-heading">Threat intel and weaknesses</h2>
      <Loaded load={load} reload={reload} what="what is known">
        {({ indicators, weaknesses }) =>
          indicators.length + weaknesses.length === 0 ? (
            <p className="muted">No stored indicator, decoy or open vulnerability matches this incident.</p>
          ) : (
            <>
              <ul className="pairs">
                {indicators.map((item) => (
                  <li key={item.indicator_id}>
                    <span>
                      <span className="mono break">{item.value}</span> {item.purpose === "decoy" && <Badge tone="bad">Decoy</Badge>}
                      <span className="cell-note">{item.source}{item.note && `: ${item.note}`}. In {item.events} events.</span>
                    </span>
                    <AlertSeverity severity={item.severity} />
                  </li>
                ))}
                {weaknesses.map((item) => (
                  <li key={item.vulnerability_id}>
                    <span>
                      <Link className="mono" to={`/vulnerabilities?q=${encodeURIComponent(item.cve)}`}>{item.cve}</Link>
                      <span className="cell-note">{item.title}, open on {item.asset_id}</span>
                    </span>
                    <AlertSeverity severity={item.severity} />
                  </li>
                ))}
              </ul>
              <p className="card__note">Context for the analyst. The risk score does not use it.</p>
            </>
          )
        }
      </Loaded>
    </section>
  );
}
