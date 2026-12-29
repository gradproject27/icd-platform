import { Link } from "react-router";
import type { IncidentSummary } from "../api/proposed";

const WHY = {
  decided: "A person had already decided about that incident, so it was left as it is.",
  size_cap: "That incident had reached the largest size.",
} as const;

const IncidentLink = ({ id }: { id: string }) => (
  <Link className="mono" to={`/incidents/${encodeURIComponent(id)}`}>
    {id}
  </Link>
);

/** Says that an attack goes on in another incident, before this one or after it. */
export function Continuation({ summary: { continues, continued_by: later } }: { summary: IncidentSummary }) {
  if (continues === null && later.length === 0) return null;
  return (
    <div className="box" role="note" aria-label="The same attack in other incidents">
      {continues && (
        <p>
          This incident continues <IncidentLink id={continues.incident_id} />. {WHY[continues.reason]}
        </p>
      )}
      {later.length > 0 && (
        <p>
          The attack went on after this incident:{" "}
          {later.map((id, index) => (
            <span key={id}>
              {index > 0 && ", "}
              <IncidentLink id={id} />
            </span>
          ))}
          .
        </p>
      )}
    </div>
  );
}
