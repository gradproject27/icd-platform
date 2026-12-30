import { useState } from "react";
import { Link } from "react-router";
import type { Risk } from "../api/c1";
import { chooseTreatment, closeRisk, decideAcceptance, listRisks } from "../api/console";
import { can, useCurrentUser } from "../auth/useCurrentUser";
import { DataTable, type DataTableColumn } from "../components/DataTable";
import { IconReview } from "../components/icons";
import { Badge, Chips, Empty, Loaded, NoticeLine, PageHeader } from "../components/Page";
import { Pager } from "../components/Pager";
import { formText, useAction } from "../hooks/useAction";
import { useLoad } from "../hooks/useLoad";
import { oneOf, useUrlFilters } from "../hooks/useUrlFilters";
import { CHOICES, LEVEL_TONES, RISK_STATES, dayFromToday } from "../incidents/register";
import { Projected } from "../incidents/RiskAfterResponse";
import { PAGE_LABELS } from "../labels";
import { Dialog } from "../shell/Dialog";
import { LEVEL_LABELS } from "./impact";

const PAGE_SIZE = 50;
type Choice = keyof typeof CHOICES;
type Treatment = Risk["treatments"][number];
const STATE_KEYS = Object.keys(RISK_STATES) as Risk["state"][];
const CHOICE_KEYS = Object.keys(CHOICES) as Choice[];

/** One line for one decision, with every person who took part in it. */
function treatmentText({ choice, party, until, state, proposed_by, signed_by, sign_reason, end_reason }: Treatment): string {
  const what = `${CHOICES[choice][0]}${party ? ` to ${party}` : ""}, until ${until}, by ${proposed_by}`;
  if (state === "pending") return `${what}. Waits for another Risk Owner.`;
  if (state === "refused") return `${what}. Refused by ${signed_by}: ${sign_reason}`;
  const signature = signed_by ? `. Signed by ${signed_by}: ${sign_reason}` : "";
  return `${what}${signature}${end_reason ? `. Ended: ${end_reason}` : ""}`;
}

/** The risks that somebody has to answer for, and what was decided about each of them. */
export function RiskRegisterPage() {
  const user = useCurrentUser();
  const mayWrite = can(user, "risks.write");
  const maySign = can(user, "risks.sign");
  const me = user.kind === "known" ? user.user : null;
  const filters = useUrlFilters();
  const state = oneOf(filters.get("state"), STATE_KEYS);
  const query = { state, limit: PAGE_SIZE, offset: filters.offset };
  const { load, reload } = useLoad((signal) => listRisks(query, signal), "the risk register", JSON.stringify(query));
  const { busy, notice, run } = useAction();
  const [dialog, setDialog] = useState<{ kind: "treat" | "sign" | "close"; risk: Risk; treatment?: Treatment; days: number } | null>(null);
  const [choice, setChoice] = useState<Choice>("mitigate");
  const done = () => {
    setDialog(null);
    reload();
  };

  const actions = (risk: Risk, days: number) => {
    const waiting = risk.treatments.find((one) => one.state === "pending");
    const active = risk.treatments.find((one) => one.state === "active");
    return (
      <>
        {waiting && maySign && (waiting.proposed_by === me ? <span className="cell-note">You proposed it, so another Risk Owner must sign.</span> : <button type="button" aria-label={`Sign or refuse R-${risk.risk_id}`} onClick={() => setDialog({ kind: "sign", risk, treatment: waiting, days })}>Sign or refuse</button>)}{" "}
        {mayWrite && <button type="button" aria-label={`Treat R-${risk.risk_id}`} onClick={() => { setChoice("mitigate"); setDialog({ kind: "treat", risk, days }); }}>{active ? "Change treatment" : "Treat"}</button>}{" "}
        {active && active.choice !== "accept" && maySign && active.proposed_by !== me && <button type="button" aria-label={`Close R-${risk.risk_id}`} onClick={() => setDialog({ kind: "close", risk, treatment: active, days })}>Close</button>}
      </>
    );
  };

  return (
    <section>
      <PageHeader title={PAGE_LABELS.riskRegister}>
        Every risk here is mitigated, transferred, avoided or accepted. An acceptance counts only after a second person, a Risk Owner, has signed it with a reason and an end date. A treatment never changes the level: only a repair or a new rating does. Add a risk from an incident or from a vulnerability.
      </PageHeader>
      <NoticeLine notice={dialog ? null : notice} />
      <Loaded load={load} reload={reload} what="the risk register">
        {(page) => (
          <>
            <Chips
              label="State"
              value={state ?? ""}
              options={[["", "Not closed", STATE_KEYS.filter((key) => key !== "closed").reduce((sum, key) => sum + (page.by_state[key] ?? 0), 0)], ...STATE_KEYS.map((key) => [key, RISK_STATES[key][0], page.by_state[key] ?? 0] as const)]}
              onChange={(value) => filters.set("state", value)}
            />
            {page.items.length === 0 ? (
              <Empty title={state ? "No risk is in this state" : "No risk is on the register"} icon={<IconReview />}>
                This is not a statement that you have none. Open an incident or a vulnerability and put its risk here.
              </Empty>
            ) : (
              <DataTable
                caption="Risk register"
                rows={page.items}
                rowKey={(risk) => String(risk.risk_id)}
                columns={
                  [
                    { key: "risk", header: "Risk", rowHeader: true, renderCell: (risk) => <>R-{risk.risk_id}: {risk.incident_id ? <Link to={`/incidents/${encodeURIComponent(risk.incident_id)}`}>{risk.title}</Link> : <Link to={`/vulnerabilities?status=all&q=${encodeURIComponent(risk.title.split(":")[0]!)}`}>{risk.title}</Link>}<span className="cell-note">{risk.description}</span></> },
                    { key: "asset", header: "Asset", renderCell: (risk) => <><span className="mono">{risk.asset_id ?? "Not named"}</span><span className="cell-note">Owner: {risk.owner ?? "nobody is named"}</span></> },
                    { key: "level", header: "Risk now", renderCell: (risk) => <><Badge tone={LEVEL_TONES[risk.level]}>{LEVEL_LABELS[risk.level]}</Badge><span className="cell-note">{risk.level_reason}</span>{risk.after_response?.projected && <span className="cell-note">After the response: <Projected risk={risk.after_response.projected} /></span>}</> },
                    { key: "state", header: "State", renderCell: (risk) => <><Badge tone={RISK_STATES[risk.state][1]}>{RISK_STATES[risk.state][0]}</Badge>{risk.overdue && <> <Badge tone="bad">Overdue</Badge></>}{risk.closed_by && <span className="cell-note">{risk.close_reason} ({risk.closed_by})</span>}</> },
                    {
                      key: "treatment",
                      header: "Treatment",
                      renderCell: ({ treatments: [last, ...earlier] }) =>
                        last ? (
                          <>
                            {last.plan}
                            <span className="cell-note">{treatmentText(last)}</span>
                            {earlier.length > 0 && <details><summary>{earlier.length} earlier</summary><ul>{earlier.map((one) => <li key={one.treatment_id}>{one.plan}<span className="cell-note">{treatmentText(one)}</span></li>)}</ul></details>}
                          </>
                        ) : <span className="muted">None</span>,
                    },
                    ...(mayWrite ? [{ key: "action", header: "Action", renderCell: (risk: Risk) => (risk.state === "closed" ? null : actions(risk, page.max_accepted_days)) }] : []),
                  ] satisfies DataTableColumn<Risk>[]
                }
              />
            )}
            <Pager total={page.total} limit={PAGE_SIZE} offset={filters.offset} what="risks" onOffset={(value) => filters.set("offset", value ? String(value) : null)} />
          </>
        )}
      </Loaded>
      {dialog?.kind === "treat" && (
        <Dialog title={`Treat R-${dialog.risk.risk_id}`} onClose={() => setDialog(null)}>
          <form
            className="stack"
            onSubmit={(event) => {
              event.preventDefault();
              const text = formText(event.currentTarget);
              void run(
                chooseTreatment(dialog.risk.risk_id, { choice, plan: text("plan"), until: text("until"), party: choice === "transfer" ? text("party") : null }),
                choice === "accept" ? `R-${dialog.risk.risk_id} waits for the signature of another Risk Owner.` : "Saved.",
                done,
              );
            }}
          >
            <NoticeLine notice={notice} />
            <label className="field">Treatment<select name="choice" value={choice} onChange={(event) => setChoice(event.target.value as Choice)}>{CHOICE_KEYS.map((key) => <option key={key} value={key}>{CHOICES[key][0]}</option>)}</select></label>
            <p className="muted">{CHOICES[choice][1]}.</p>
            {choice === "transfer" && <label className="field">Who takes it?<input name="party" required maxLength={120} /></label>}
            <label className="field">{choice === "accept" ? "Why can it be accepted?" : "What will be done?"}<textarea name="plan" rows={3} maxLength={2000} required /></label>
            <label className="field">{choice === "accept" ? "Last day of the acceptance" : "Done by"}<input name="until" type="date" required min={dayFromToday(0)} max={choice === "accept" ? dayFromToday(dialog.days) : undefined} /></label>
            <button type="submit" className="button--primary" disabled={busy}>{choice === "accept" ? "Ask for the signature" : "Save"}</button>
          </form>
        </Dialog>
      )}
      {dialog?.kind === "sign" && dialog.treatment && (
        <Dialog title={`Accept R-${dialog.risk.risk_id}?`} onClose={() => setDialog(null)}>
          <form
            className="stack"
            onSubmit={(event) => {
              event.preventDefault();
              const text = formText(event.currentTarget);
              const accept = (event.nativeEvent as SubmitEvent).submitter?.getAttribute("value") !== "refuse";
              void run(
                decideAcceptance(dialog.risk.risk_id, { treatment_id: dialog.treatment!.treatment_id, level: dialog.risk.level, accept, reason: text("reason"), until: accept ? text("until") : null }),
                accept ? `R-${dialog.risk.risk_id} is accepted until ${text("until")}.` : `The acceptance of R-${dialog.risk.risk_id} is refused.`,
                done,
              );
            }}
          >
            <NoticeLine notice={notice} />
            <p><strong>{LEVEL_LABELS[dialog.risk.level]} risk</strong>: {dialog.risk.title} on {dialog.risk.asset_id ?? "an asset that is not named"}. {dialog.risk.description}</p>
            <p>{dialog.treatment.proposed_by} proposes to accept it: {dialog.treatment.plan}</p>
            <label className="field">Your reason<textarea name="reason" rows={3} maxLength={2000} required /></label>
            <label className="field">Last day of the acceptance<input name="until" type="date" required min={dayFromToday(0)} max={dayFromToday(dialog.days)} defaultValue={dialog.treatment.until} /></label>
            <p className="muted">It ends by itself after that day, or as soon as the risk is higher than {LEVEL_LABELS[dialog.risk.level]}.</p>
            <span className="row-actions">
              <button type="submit" className="button--primary" value="sign" disabled={busy}>Sign</button>
              <button type="submit" className="button--quiet" value="refuse" disabled={busy}>Refuse</button>
            </span>
          </form>
        </Dialog>
      )}
      {dialog?.kind === "close" && dialog.treatment && (
        <Dialog title={`Close R-${dialog.risk.risk_id}`} onClose={() => setDialog(null)}>
          <form
            className="stack"
            onSubmit={(event) => {
              event.preventDefault();
              void run(closeRisk(dialog.risk.risk_id, { treatment_id: dialog.treatment!.treatment_id, reason: formText(event.currentTarget)("reason") }), `R-${dialog.risk.risk_id} is closed.`, done);
            }}
          >
            <NoticeLine notice={notice} />
            <p>{dialog.treatment.plan} ({treatmentText(dialog.treatment)})</p>
            <label className="field">How was it checked that the treatment is finished?<textarea name="reason" rows={3} maxLength={2000} required /></label>
            <button type="submit" className="button--primary" disabled={busy}>Close the risk</button>
          </form>
        </Dialog>
      )}
    </section>
  );
}
