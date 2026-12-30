import { Link } from "react-router";
import type { GovernanceControl } from "../../api/c1";
import { DataTable, type DataTableColumn } from "../../components/DataTable";
import { Badge } from "../../components/Page";
import { LEVEL_TONES } from "../../incidents/register";
import { LEVEL_LABELS } from "../impact";
import { RESULTS } from "./words";

export function ControlTable({ controls }: { controls: GovernanceControl[] }) {
  return (
    <>
      <p className="muted">
        Each line reads from the clause to the risk. An attack that got through stays here until its incident has ended and the review is approved.
      </p>
      <DataTable
        caption="Controls with clauses, documents, evidence and risks"
        rows={controls}
        rowKey={(one) => one.key}
        columns={
          [
            { key: "control", header: "Control", rowHeader: true, renderCell: (one) => <>{one.title}<span className="cell-note">{one.evidence.finding}</span></> },
            { key: "result", header: "Result", renderCell: (one) => <Badge tone={RESULTS[one.result][0]}>{RESULTS[one.result][1]}</Badge> },
            {
              key: "clauses",
              header: "Clauses",
              renderCell: (one) => <details><summary>{one.clauses.length} clauses</summary><ul>{one.clauses.map((link) => <li key={link.clause}>{link.clause}<span className="cell-note">{link.reason ? `${link.reason} (${link.linked_by})` : link.title}</span></li>)}</ul></details>,
            },
            { key: "policies", header: "Documents", renderCell: (one) => (one.policies.length ? `${one.policies.filter((doc) => doc.approved).length} of 3 approved` : <Link to="/governance?tab=policies">None yet</Link>) },
            {
              key: "drift",
              header: "Attacks that got through",
              renderCell: (one) =>
                one.drift.length ? <ul>{one.drift.slice(0, 5).map((hit) => <li key={hit.incident_id + hit.asset}><Link to={`/incidents/${encodeURIComponent(hit.incident_id)}`}>{hit.attack}</Link> on {hit.asset}</li>)}{one.drift.length > 5 && <li>and {one.drift.length - 5} more</li>}</ul> : <span className="muted">None seen</span>,
            },
            {
              key: "risks",
              header: "Risks",
              renderCell: (one) => (one.risks.length ? <>{one.risks.map((risk) => <span key={risk.risk_id}><Link to="/risk-register">R-{risk.risk_id}</Link> <Badge tone={LEVEL_TONES[risk.level]}>{LEVEL_LABELS[risk.level]}</Badge> </span>)}</> : <span className="muted">None on the register</span>),
            },
          ] satisfies DataTableColumn<GovernanceControl>[]
        }
      />
    </>
  );
}
