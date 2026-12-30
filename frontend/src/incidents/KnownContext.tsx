import { Link } from "react-router";
import { getKnowledge } from "../api/console";
import { AlertSeverity } from "../components/AlertChips";
import { Badge, Loaded } from "../components/Page";
import { useLoad } from "../hooks/useLoad";
import { ratings } from "./weakness";

/** What ICD's own lists know about the values of this incident. The score is not computed here. */
export function KnownContext({ incidentId }: { incidentId: string }) {
  const { load, reload } = useLoad((signal) => getKnowledge(incidentId, signal), "what is known", incidentId);
  return (
    <section className="box" aria-labelledby="known-heading">
      <h2 id="known-heading">Threat intel and weaknesses</h2>
      <Loaded load={load} reload={reload} what="what is known">
        {({ indicators, weaknesses, no_information }) => (
          <>
            {indicators.length + weaknesses.length === 0 && <p className="muted">No stored indicator, decoy or open weakness matches this incident.</p>}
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
                    <Link className="mono" to={`/vulnerabilities?q=${encodeURIComponent(item.cve)}`}>{item.cve}</Link>{" "}
                    <Badge tone={item.verified ? "ok" : "warn"}>{item.verified ? "Verified" : "Not verified"}</Badge>
                    <span className="cell-note">{item.title}, {item.status === "accepted" ? "accepted but not repaired" : "open"} on {item.asset_id}</span>
                    {ratings(item) && <span className="cell-note">{ratings(item)}. Information only.</span>}
                  </span>
                  <AlertSeverity severity={item.severity} />
                </li>
              ))}
            </ul>
            {weaknesses.length > 0 && <p className="card__note">Only a verified weakness that the attack uses raises the risk. The Harm row of the risk names it.</p>}
            {no_information.length > 0 && <p className="card__note">No weakness information for {no_information.join(", ")}.</p>}
          </>
        )}
      </Loaded>
    </section>
  );
}
