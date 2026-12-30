import { useState } from "react";
import { Link } from "react-router";
import { addRisk, listRisks } from "../api/console";
import { getRiskAfterResponse } from "../api/soc";
import type { ProjectedRisk } from "../api/c1";
import { can, useCurrentUser } from "../auth/useCurrentUser";
import { Badge, Loaded, NoticeLine } from "../components/Page";
import { formText, useAction } from "../hooks/useAction";
import { useLoad } from "../hooks/useLoad";
import { LEVEL_LABELS } from "../pages/impact";
import { Dialog } from "../shell/Dialog";
import { LEVEL_TONES, RISK_STATES } from "./register";

/** Before and after, always with the word "projected": no real system was changed. */
export const Projected = ({ risk }: { risk: ProjectedRisk }) => (
  <>
    <Badge tone={LEVEL_TONES[risk.before]}>{LEVEL_LABELS[risk.before]} {risk.before_score}</Badge>{" "}
    <span aria-hidden="true">→</span><span className="sr-only">to</span>{" "}
    <Badge tone={LEVEL_TONES[risk.after]}>{LEVEL_LABELS[risk.after]} {risk.after_score}, projected</Badge>
  </>
);

/** What the simulated response would do to the risk, and the entry of the incident in the register. */
export function RiskAfterResponse({ incidentId, status }: { incidentId: string; status: string }) {
  const user = useCurrentUser();
  const { load, reload } = useLoad((signal) => getRiskAfterResponse(incidentId, signal), "the risk after the response", `${incidentId}|${status}`);
  return (
    <section className="box" aria-labelledby="after-heading">
      <h2 id="after-heading">Risk after the response</h2>
      <Loaded load={load} reload={reload} what="the risk after the response">
        {({ projected, explanation }) => (
          <>
            {projected && <p><Projected risk={projected} /></p>}
            <p>{explanation} {projected?.reason}</p>
          </>
        )}
      </Loaded>
      {can(user, "risks.read") && <RegisterEntry incidentId={incidentId} mayWrite={can(user, "risks.write")} />}
    </section>
  );
}

function RegisterEntry({ incidentId, mayWrite }: { incidentId: string; mayWrite: boolean }) {
  const { load, reload } = useLoad((signal) => listRisks({ incident_id: incidentId }, signal), "the risk register", incidentId);
  const { busy, notice, run } = useAction();
  const [adding, setAdding] = useState(false);
  return (
    <Loaded load={load} reload={reload} what="the risk register">
      {({ items }) => {
        const entry = items.find((item) => item.state !== "closed");
        return (
          <>
            {entry ? (
              <p>
                <Link to="/risk-register">R-{entry.risk_id} on the risk register</Link> <Badge tone={RISK_STATES[entry.state][1]}>{RISK_STATES[entry.state][0]}</Badge>
              </p>
            ) : (
              <p>
                <span className="muted">This risk is not on the risk register.</span>{" "}
                {mayWrite && <button type="button" onClick={() => setAdding(true)}>Put it on the register</button>}
              </p>
            )}
            {adding && (
              <Dialog title="Put this risk on the register" onClose={() => setAdding(false)}>
                <form
                  className="stack"
                  onSubmit={(event) => {
                    event.preventDefault();
                    const text = formText(event.currentTarget);
                    void run(addRisk({ incident_id: incidentId, description: text("description") }), "Saved.", () => {
                      setAdding(false);
                      reload();
                    });
                  }}
                >
                  <NoticeLine notice={notice} />
                  <label className="field">What could it do to the business?<textarea name="description" rows={3} maxLength={2000} required /></label>
                  <button type="submit" className="button--primary" disabled={busy}>Save</button>
                </form>
              </Dialog>
            )}
          </>
        );
      }}
    </Loaded>
  );
}
