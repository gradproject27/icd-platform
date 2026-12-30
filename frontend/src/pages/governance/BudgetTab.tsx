import { useState } from "react";
import type { BudgetOption, BudgetPlan, PlanRisk } from "../../api/c1";
import type { Level } from "../../api/contracts";
import { addOption, getBudget, removeOption } from "../../api/grc";
import { can, useCurrentUser } from "../../auth/useCurrentUser";
import { DataTable, type DataTableColumn } from "../../components/DataTable";
import { Badge, Card, Empty, Loaded, NoticeLine, Stat, StatRow } from "../../components/Page";
import { formText, useAction } from "../../hooks/useAction";
import { useLoad } from "../../hooks/useLoad";
import { useUrlFilters } from "../../hooks/useUrlFilters";
import { LEVEL_TONES } from "../../incidents/register";
import { LEVEL_LABELS } from "../impact";

const LEVELS = Object.keys(LEVEL_LABELS) as Level[];
const money = (value: number) => value.toLocaleString("en");
const Rating = ({ level }: { level: Level }) => <Badge tone={LEVEL_TONES[level]}>{LEVEL_LABELS[level]}</Badge>;

function AddOption({ plan, onDone }: { plan: BudgetPlan; onDone: () => void }) {
  const { busy, notice, setNotice, run } = useAction();
  const lowerable = plan.risks.filter((risk) => risk.before !== "very_low");
  if (lowerable.length === 0) return null;
  return (
    <Card title="Add something you could buy or do" note={`At most ${plan.max_options}. The cost and the new levels are your own estimate; ICD has no price list.`}>
      <form
        className="stack"
        onSubmit={(event) => {
          event.preventDefault();
          const form = event.currentTarget;
          const text = formText(form);
          const effects = lowerable.flatMap((risk) => (text(`after-${risk.risk_id}`) ? [{ risk_id: risk.risk_id, level_after: text(`after-${risk.risk_id}`) as Level }] : []));
          const [first, ...rest] = effects;
          if (!first) return setNotice({ bad: true, text: "Choose at least one risk that it lowers." });
          void run(addOption({ title: text("title"), cost: Number(text("cost")), reason: text("reason"), effects: [first, ...rest] }), "Added.", () => {
            form.reset();
            onDone();
          });
        }}
      >
        <label className="field">What is it?<input name="title" required maxLength={300} /></label>
        <label className="field">Cost<input name="cost" type="number" min={0} max={1_000_000_000} step={1} required /></label>
        {lowerable.map((risk) => (
          <label key={risk.risk_id} className="field">
            R-{risk.risk_id} {risk.title}{risk.asset_id && ` on ${risk.asset_id}`}, now {LEVEL_LABELS[risk.before]}. After it:
            <select name={`after-${risk.risk_id}`} defaultValue=""><option value="">No change</option>{LEVELS.slice(0, LEVELS.indexOf(risk.before)).map((level) => <option key={level} value={level}>{LEVEL_LABELS[level]}</option>)}</select>
          </label>
        ))}
        <label className="field">Why would the risk fall that far?<textarea name="reason" rows={2} maxLength={2000} required /></label>
        <NoticeLine notice={notice} />
        <button type="submit" className="button--primary" disabled={busy}>Add</button>
      </form>
    </Card>
  );
}

/** The options that take away the most risk inside a budget; every combination is compared. */
export function BudgetTab() {
  const mayWrite = can(useCurrentUser(), "governance.write");
  const filters = useUrlFilters();
  const budget = Math.min(1_000_000_000, Math.max(0, Math.floor(Number(filters.get("budget")) || 0)));
  const [typed, setTyped] = useState(String(budget || ""));
  const { load, reload } = useLoad((signal) => getBudget(budget, signal), "the budget plan", String(budget));
  const { busy, notice, run } = useAction();
  return (
    <>
      <form
        className="form-line"
        onSubmit={(event) => {
          event.preventDefault();
          filters.set("budget", typed);
        }}
      >
        <label className="field">Your budget<input type="number" min={0} max={1_000_000_000} value={typed} onChange={(event) => setTyped(event.target.value)} /></label>
        <button type="submit" className="button--primary">Find the best choice</button>
      </form>
      <NoticeLine notice={notice} />
      <Loaded load={load} reload={reload} what="the budget plan">
        {(plan) => (
          <>
            {plan.risks.length === 0 && <Empty title="The risk register has no open risk">Put a risk on the register first. The plan lowers the risks that are there.</Empty>}
            {plan.options.length > 0 && (
              <>
                <StatRow>
                  <Stat label="Spent" value={money(plan.spent)} note={`of ${money(plan.budget)}`} />
                  <Stat label="Points of risk now" value={plan.points_before} />
                  <Stat label="Expected after it" value={plan.points_after} tone="accent" note="An estimate, not a result" />
                </StatRow>
                <DataTable
                  caption="Options"
                  rows={plan.options}
                  rowKey={(one) => String(one.option_id)}
                  columns={
                    [
                      { key: "title", header: "Option", rowHeader: true, renderCell: (one) => <>{one.title}<span className="cell-note">{one.reason} ({one.added_by})</span></> },
                      { key: "cost", header: "Cost", renderCell: (one) => money(one.cost) },
                      { key: "saved", header: "Points it takes away alone", renderCell: (one) => one.saved },
                      { key: "chosen", header: "In the plan", renderCell: (one) => (one.chosen ? <Badge tone="ok">Buy</Badge> : <span className="muted">No</span>) },
                      ...(mayWrite ? [{ key: "remove", header: "Remove", renderCell: (one: BudgetOption) => <button type="button" className="button--quiet" disabled={busy} aria-label={`Remove ${one.title}`} onClick={() => void run(removeOption(one.option_id), "Removed.", reload)}>Remove</button> }] : []),
                    ] satisfies DataTableColumn<BudgetOption>[]
                  }
                />
              </>
            )}
            {plan.risks.length > 0 && (
              <DataTable
                caption="Open risks before and after the plan"
                rows={plan.risks}
                rowKey={(risk) => String(risk.risk_id)}
                columns={
                  [
                    { key: "risk", header: "Risk", rowHeader: true, renderCell: (risk) => <>R-{risk.risk_id}: {risk.title}<span className="cell-note">{risk.asset_id}</span></> },
                    { key: "before", header: "Now", renderCell: (risk) => <Rating level={risk.before} /> },
                    { key: "after", header: "Expected with the plan", renderCell: (risk) => <Rating level={risk.after} /> },
                  ] satisfies DataTableColumn<PlanRisk>[]
                }
              />
            )}
            {mayWrite && <AddOption plan={plan} onDone={reload} />}
          </>
        )}
      </Loaded>
    </>
  );
}
