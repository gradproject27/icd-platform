import { useState } from "react";
import type { ClauseState, Governance, GovernanceControl } from "../../api/c1";
import { getGovernance, linkClause } from "../../api/grc";
import { can, useCurrentUser } from "../../auth/useCurrentUser";
import { DataTable, type DataTableColumn } from "../../components/DataTable";
import { Badge, Chips, Loaded, NoticeLine, Stat, StatRow } from "../../components/Page";
import { formText, useAction } from "../../hooks/useAction";
import { useLoad } from "../../hooks/useLoad";
import { useUrlFilters } from "../../hooks/useUrlFilters";
import { Dialog } from "../../shell/Dialog";
import { ControlTable } from "./ControlTable";
import { RESULTS } from "./words";

const KEYS = Object.keys(RESULTS) as ClauseState["result"][];

function Clauses({ data, onLink }: { data: Governance; onLink: ((clause: ClauseState) => void) | null }) {
  const filters = useUrlFilters();
  const chosen = data.standards.find((one) => one.key === filters.get("standard")) ?? data.standards[0]!;
  const names = new Map(data.controls.map((one) => [one.key, one.title]));
  const all = data.standards.flatMap((one) => one.clauses);
  return (
    <>
      <StatRow>
        {KEYS.map((key) => <Stat key={key} label={RESULTS[key][1]} value={all.filter((one) => one.result === key).length} tone={RESULTS[key][0]} />)}
      </StatRow>
      <Chips label="Standard" value={chosen.key} options={data.standards.map((one) => [one.key, one.title, one.clauses.length] as const)} onChange={(value) => filters.set("standard", value)} />
      <p className="muted">{chosen.about}. {chosen.url && <a href={chosen.url} target="_blank" rel="noreferrer">Read the source</a>} ICD holds short titles of the clauses it uses, not the text and not every clause. Compare them with your own copy.</p>
      <DataTable
        caption={`Clauses of ${chosen.title}`}
        rows={chosen.clauses}
        rowKey={(one) => one.clause}
        columns={
          [
            { key: "clause", header: "Clause", rowHeader: true, renderCell: (one) => <>{one.clause.split(":").slice(1).join(":")}<span className="cell-note">{one.title}</span></> },
            { key: "result", header: "Result", renderCell: (one) => <Badge tone={RESULTS[one.result][0]}>{RESULTS[one.result][1]}</Badge> },
            { key: "controls", header: "Controls of ICD", renderCell: (one) => one.controls.map((key) => names.get(key)).join(", ") || <span className="muted">None</span> },
            ...(onLink ? [{ key: "link", header: "Link", renderCell: (one: ClauseState) => <button type="button" aria-label={`Link a control to ${one.clause}`} onClick={() => onLink(one)}>Link a control</button> }] : []),
          ] satisfies DataTableColumn<ClauseState>[]
        }
      />
    </>
  );
}

/** Clause, control, policy, evidence, attack and risk in one chain (view "controls"), or the clauses. */
export function StandardsTab({ view }: { view: "standards" | "controls" }) {
  const mayWrite = can(useCurrentUser(), "governance.write");
  const { load, reload, setData } = useLoad(getGovernance, "the standards");
  const { busy, notice, run } = useAction();
  const [linking, setLinking] = useState<ClauseState | null>(null);
  return (
    <Loaded load={load} reload={reload} what="the standards">
      {(data) => (
        <>
          <NoticeLine notice={linking ? null : notice} />
          {view === "controls" ? <ControlTable controls={data.controls} /> : <Clauses data={data} onLink={mayWrite ? setLinking : null} />}
          {linking && (
            <Dialog title={`Link a control to ${linking.clause}`} onClose={() => setLinking(null)}>
              <form
                className="stack"
                onSubmit={(event) => {
                  event.preventDefault();
                  const text = formText(event.currentTarget);
                  void run(linkClause({ clause: linking.clause, control: text("control"), reason: text("reason") }), "Linked.", (next) => {
                    setData(next);
                    setLinking(null);
                  });
                }}
              >
                <p>{linking.title}</p>
                <label className="field">Control<select name="control">{data.controls.filter((one: GovernanceControl) => !linking.controls.includes(one.key)).map((one) => <option key={one.key} value={one.key}>{one.title}</option>)}</select></label>
                <label className="field">Why does it help to meet this clause?<textarea name="reason" rows={3} maxLength={2000} required /></label>
                <NoticeLine notice={notice} />
                <button type="submit" className="button--primary" disabled={busy}>Link</button>
              </form>
            </Dialog>
          )}
        </>
      )}
    </Loaded>
  );
}
