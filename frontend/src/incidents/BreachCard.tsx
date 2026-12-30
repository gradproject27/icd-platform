import { useState } from "react";
import { Link } from "react-router";
import type { BreachFile, BreachInput } from "../api/c1";
import { confirmBreach, getBreach, withdrawBreach } from "../api/grc";
import { can, useCurrentUser } from "../auth/useCurrentUser";
import { Badge, Card, Loaded, NoticeLine } from "../components/Page";
import { RelativeAbsoluteTime } from "../components/RelativeAbsoluteTime";
import { formatLocalDateTime } from "../countdown/clock";
import { formText, localInput, useAction } from "../hooks/useAction";
import { useLoad } from "../hooks/useLoad";
import { Dialog } from "../shell/Dialog";

/** Was personal data exposed? Only a person says so, and only then the reporting clocks start. */
export function BreachCard({ incidentId, version, onChanged }: { incidentId: string; version: string; onChanged: () => void }) {
  const mayConfirm = can(useCurrentUser(), "breaches.confirm");
  const { load, reload, setData } = useLoad((signal) => getBreach(incidentId, signal), "the breach", `${incidentId}|${version}`);
  const { busy, notice, run } = useAction();
  const [dialog, setDialog] = useState<"confirm" | "withdraw" | null>(null);
  const save = (action: Promise<BreachFile>, text: string) =>
    void run(action, text, (file) => {
      setData(file);
      setDialog(null);
      onChanged();
    });
  return (
    <Card title="Breach of personal data" note="ICD sends no report. It keeps the clock and the record">
      <NoticeLine notice={dialog ? null : notice} />
      <Loaded load={load} reload={reload} what="the breach">
        {({ breach, withdrawn, personal_data, unknown_assets, duties, call_now, laws }) => (
          <>
            {breach ? (
              <>
                <p><Badge tone="bad">Confirmed</Badge> {breach.what}</p>
                <p className="card__note">
                  By {breach.confirmed_by}, {formatLocalDateTime(breach.confirmed_at)}. Aware since {formatLocalDateTime(breach.aware_at)}. People: {breach.people ?? "not known yet"}{breach.high_risk && ", high risk for them"}.
                </p>
                <ul className="pairs">
                  {duties.map((duty) => {
                    const late = duty.due_at !== null && Date.parse(duty.met_at ?? new Date().toISOString()) > Date.parse(duty.due_at);
                    return (
                      <li key={duty.key}>
                        <span>
                          {duty.text}
                          <span className="cell-note">{laws.find((law) => law.law === duty.law)?.title}, {duty.clause}. {duty.period}</span>
                          {duty.due_at && !duty.met_at && <span className="cell-note">Due <RelativeAbsoluteTime iso={duty.due_at} /></span>}
                        </span>
                        {duty.due_at ? (
                          <Badge tone={duty.met_at ? (late ? "warn" : "ok") : late ? "bad" : "accent"}>{duty.met_at ? (late ? "Met late" : "Met") : late ? "Overdue" : "Running"}</Badge>
                        ) : (
                          <Badge>No clock</Badge>
                        )}
                      </li>
                    );
                  })}
                </ul>
                <p className="card__note">Record a finished report under Deadlines. A lawyer decides which law applies.</p>
                {mayConfirm && <button type="button" className="button--quiet" onClick={() => setDialog("withdraw")}>No data was exposed after all</button>}
              </>
            ) : (
              <>
                <p>{withdrawn.length ? "The breach was withdrawn." : "Nobody has confirmed that personal data was exposed."}</p>
                {personal_data.length > 0 ? (
                  <p className="card__note">Look at this: {personal_data.map((one) => `${one.asset_id} holds ${one.holds}`).join(", ")}. That proves nothing yet.</p>
                ) : (
                  <p className="card__note">By the asset register, no attacked asset holds personal data.</p>
                )}
                {unknown_assets > 0 && <p className="card__note">Attacked assets without a business profile: {unknown_assets}.</p>}
                {mayConfirm && <button type="button" onClick={() => setDialog("confirm")}>Confirm a breach</button>}
              </>
            )}
            {withdrawn.map((one) => <p key={one.confirmed_at} className="card__note">Withdrawn by {one.withdrawn_by}: {one.withdraw_reason}</p>)}
            {call_now.length > 0 && (
              <>
                <h3>Call now</h3>
                <ul className="pairs">
                  {call_now.map((role) => (
                    <li key={role.role}>
                      <span>{role.title}<span className="cell-note">{role.duty}</span></span>
                      <span>{role.person ? <>{role.person}<span className="cell-note">{role.contact}{role.deputy && `. Deputy: ${role.deputy}`}</span></> : <Link to="/response-team">Nobody is named</Link>}</span>
                    </li>
                  ))}
                </ul>
              </>
            )}
            {dialog === "confirm" && (
              <Dialog title="Confirm a breach of personal data" onClose={() => setDialog(null)}>
                <form
                  className="stack"
                  onSubmit={(event) => {
                    event.preventDefault();
                    const form = event.currentTarget;
                    const text = formText(form);
                    save(
                      confirmBreach(incidentId, {
                        what: text("what"),
                        laws: new FormData(form).getAll("law") as unknown as BreachInput["laws"],
                        people: text("people") ? Number(text("people")) : null,
                        high_risk: new FormData(form).has("high_risk"),
                        aware_at: new Date(text("aware")).toISOString(),
                      }),
                      "Confirmed. The clocks run.",
                    );
                  }}
                >
                  <label className="field">Which data was exposed, and how do you know?<textarea name="what" rows={3} maxLength={2000} required autoFocus /></label>
                  <label className="field">When did you learn of it?<input name="aware" type="datetime-local" max={localInput(new Date())} defaultValue={localInput(new Date())} required /></label>
                  <label className="field">How many people (empty: not known yet)<input name="people" type="number" min={0} /></label>
                  <fieldset>
                    <legend>Laws and contracts that may apply</legend>
                    {laws.map((law) => <label key={law.law}><input type="checkbox" name="law" value={law.law} defaultChecked={law.law === "egypt_pdpl"} /> {law.title}<span className="cell-note">{law.applies}</span></label>)}
                  </fieldset>
                  <label><input type="checkbox" name="high_risk" /> The risk for these people is high</label>
                  <NoticeLine notice={notice} />
                  <button type="submit" className="button--primary" disabled={busy}>Confirm and start the clocks</button>
                </form>
              </Dialog>
            )}
            {dialog === "withdraw" && (
              <Dialog title="Withdraw the breach" onClose={() => setDialog(null)}>
                <form
                  className="stack"
                  onSubmit={(event) => {
                    event.preventDefault();
                    save(withdrawBreach(incidentId, formText(event.currentTarget)("reason")), "Withdrawn. The record stays.");
                  }}
                >
                  <label className="field">How do you know that no data was exposed?<textarea name="reason" rows={3} maxLength={2000} required autoFocus /></label>
                  <NoticeLine notice={notice} />
                  <button type="submit" disabled={busy}>Withdraw it and stop its clocks</button>
                </form>
              </Dialog>
            )}
          </>
        )}
      </Loaded>
    </Card>
  );
}
