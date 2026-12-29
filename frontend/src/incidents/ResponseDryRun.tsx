import type { ScenarioPreview } from "../api/c1";
import { getPreview } from "../api/soc";
import { DataTable, type DataTableColumn } from "../components/DataTable";
import { PageState } from "../components/PageState";
import { useLoad } from "../hooks/useLoad";
import { SAFETY_REASON_LABELS } from "../labels";
import { Projected } from "./RiskAfterResponse";

/** What each scenario would do to this incident, and what the policy asks for. Records nothing. */
export function ResponseDryRun({ incidentId, refreshKey }: { incidentId: string; refreshKey: string }) {
  const { load, reload } = useLoad(
    (signal) => getPreview(incidentId, signal),
    "the dry run",
    `${incidentId}|${refreshKey}`,
  );
  return (
    <section className="box" aria-labelledby="dry-run-heading">
      <h2 id="dry-run-heading">Dry run: what each response would do</h2>
      {load.kind === "loading" && <PageState kind="loading" message="Checking the scenarios…" />}
      {load.kind === "error" && <PageState kind="error" message={load.message} onRetry={reload} />}
      {load.kind === "ready" && (
        <>
          <p>
            <strong>
              {load.data.automatic_allowed
                ? "The policy lets the system act by itself when nobody decides in time."
                : "A person must decide."}
            </strong>{" "}
            {load.data.safety_reasons.length > 0 &&
              `Reason: ${load.data.safety_reasons.map((reason) => SAFETY_REASON_LABELS[reason]).join("; ")}. `}
            <span className="muted">{load.data.asset_explanation}</span>
          </p>
          {load.data.scenarios.length === 0 ? (
            <p className="muted">The scenarios appear when the analysis has ended and the targets are known.</p>
          ) : (
            <DataTable
              caption="Dry run of the scenarios"
              rows={load.data.scenarios}
              rowKey={(scenario) => scenario.scenario_id}
              columns={
                [
                  {
                    key: "scenario",
                    header: "Scenario",
                    rowHeader: true,
                    renderCell: (s) => (
                      <>
                        {s.scenario_id}: {s.title}
                        {s.recommended && <div className="cell-note">Recommended</div>}
                      </>
                    ),
                  },
                  {
                    key: "target",
                    header: "Would act on",
                    renderCell: ({ target, missing }) =>
                      missing ? (
                        <span className="muted">Not possible: {missing}</span>
                      ) : (
                        <span className="mono">{[target?.host, target?.ip, target?.account].filter(Boolean).join(", ") || "-"}</span>
                      ),
                  },
                  { key: "after", header: "Risk after it", renderCell: (s) => (s.risk_after ? <><Projected risk={s.risk_after} /><div className="cell-note">{s.risk_after.reason}</div></> : <span className="muted">{s.missing ? "-" : "As it is now"}</span>) },
                  { key: "impact", header: "Impact", renderCell: (s) => s.impact },
                  { key: "revert", header: "How it is undone", renderCell: (s) => s.revert },
                ] satisfies DataTableColumn<ScenarioPreview>[]
              }
            />
          )}
          {load.data.scenarios.some((s) => s.comment_required) && (
            <p className="note">An approval here needs a comment that says why.</p>
          )}
        </>
      )}
    </section>
  );
}
