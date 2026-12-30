import { useState } from "react";
import { Link } from "react-router";
import type { RatingItem, RatingResult, RatingRound, RatingShare, RoundList } from "../api/c1";
import type { Level } from "../api/contracts";
import { endRound, getRatingResults, getRounds, getSheet, rateItem, startRound } from "../api/grc";
import { can, useCurrentUser } from "../auth/useCurrentUser";
import { DataTable, type DataTableColumn } from "../components/DataTable";
import { minutesText } from "../components/duration";
import { Badge, Card, Empty, Loaded, NoticeLine, PageHeader, Stat, StatRow, type Tone } from "../components/Page";
import { formatLocalDateTime } from "../countdown/clock";
import { formText, useAction } from "../hooks/useAction";
import { useLoad } from "../hooks/useLoad";
import { useUrlFilters } from "../hooks/useUrlFilters";
import { LEVEL_TONES } from "../incidents/register";
import { PAGE_LABELS } from "../labels";
import { DATA_LABELS, LEVEL_LABELS } from "./impact";

const LEVELS = Object.keys(LEVEL_LABELS) as Level[];
const STATES: Record<RatingRound["state"], [Tone, string]> = { open: ["accent", "Open"], closed: ["ok", "Closed"], cancelled: ["quiet", "Cancelled"] };
const percent = (share: number) => `${Math.round(share * 100)}%`;
const shareNote = (one: RatingShare, of: number) => `${one.count} of ${of}; likely between ${percent(one.low)} and ${percent(one.high)}`;
const figure = (value: number | null) => (value === null ? null : value.toFixed(2));

function Facts({ item }: { item: RatingItem }) {
  const { assets, events, suspicious_events, first_event_at, last_event_at } = item.facts;
  const counted = events.reduce((sum, event) => sum + event.times, 0);
  return (
    <>
      <p>{suspicious_events} suspicious events from {formatLocalDateTime(first_event_at)} to {formatLocalDateTime(last_event_at)}{counted < suspicious_events && `; ${counted} of them are shown`}. Events that say the same share one line.</p>
      {assets.map((asset) => (
        <p key={asset.name}>
          <strong>{asset.name}</strong>:{" "}
          {asset.registered
            ? [
                asset.business_function,
                asset.service && `service ${asset.service}`,
                asset.environment,
                asset.data_class && (DATA_LABELS as Record<string, string>)[asset.data_class],
                asset.wrong_data_damage && `wrong data would do ${LEVEL_LABELS[asset.wrong_data_damage].toLowerCase()} damage`,
                asset.max_downtime_minutes != null && `may be down for ${minutesText(asset.max_downtime_minutes)}`,
                asset.open_weaknesses?.length ? `known weakness ${asset.open_weaknesses.join(", ")}` : null,
              ].filter(Boolean).join(", ")
            : "not in the asset register, so nothing is known about it"}
        </p>
      ))}
      <DataTable
        caption={`Events of case ${item.number}`}
        rows={events.map((event, index) => ({ ...event, index }))}
        rowKey={(event) => String(event.index)}
        columns={
          [
            { key: "at", header: "First time", renderCell: (event) => formatLocalDateTime(event.at) },
            { key: "what", header: "What the log says", rowHeader: true, renderCell: (event) => <>{event.summary}{event.times > 1 && ` (${event.times} times)`}<span className="cell-note">{[event.found_by.join(", "), event.attack].filter(Boolean).join(". It looks for: ")}</span></> },
            { key: "who", header: "From, to, account", renderCell: (event) => `${event.source ?? "-"} → ${event.target ?? "-"}, ${event.accounts.length > 3 ? `${event.accounts.length} accounts` : event.accounts.join(", ") || "no account"}` },
          ] satisfies DataTableColumn<RatingItem["facts"]["events"][number] & { index: number }>[]
        }
      />
    </>
  );
}

function Sheet({ roundId, onChange }: { roundId: number; onChange: () => void }) {
  const { load, reload, setData } = useLoad((signal) => getSheet(roundId, signal), "the cases", String(roundId));
  const { busy, notice, run } = useAction();
  const [chosen, setChosen] = useState<number | null>(null);
  return (
    <Loaded load={load} reload={reload} what="the cases">
      {({ round, items }) => {
        const item = items.find((one) => one.number === chosen) ?? items.find((one) => !one.mine) ?? items[0]!;
        const done = items.filter((one) => one.mine).length;
        return (
          <Card title={`Case ${item.number} of ${items.length}`} note={`${round.title}. You have rated ${done}. Judge alone, only from what is here. Names are masked, and ICD's own level is hidden until the round is closed.`}>
            <Facts item={item} />
            <form
              key={item.number}
              className="stack"
              onSubmit={(event) => {
                event.preventDefault();
                const text = formText(event.currentTarget);
                void run(rateItem(roundId, item.number, { level: text("level") as Level, note: text("note") || null }), `Case ${item.number} is stored.`, (next) => {
                  setData(next);
                  setChosen(null);
                  onChange();
                });
              }}
            >
              <fieldset className="level-choice" disabled={!round.may_rate}>
                <legend>How high is the risk for the company?</legend>
                {LEVELS.map((level) => <label key={level}><input type="radio" name="level" value={level} defaultChecked={item.mine === level} required /> {LEVEL_LABELS[level]}</label>)}
              </fieldset>
              <label className="field">Your reason, if you want<input name="note" maxLength={2000} defaultValue={item.note ?? ""} disabled={!round.may_rate} /></label>
              <NoticeLine notice={notice} />
              <span className="row-actions">
                <button type="button" disabled={item.number === 1} onClick={() => setChosen(item.number - 1)}>Back</button>
                {round.may_rate && <button type="submit" className="button--primary" disabled={busy}>Save my rating</button>}
                <button type="button" disabled={item.number === items.length} onClick={() => setChosen(item.number + 1)}>Next</button>
              </span>
              {!round.may_rate && round.state === "open" && <p className="muted">You started this round and could see ICD's levels, so you cannot rate.</p>}
            </form>
          </Card>
        );
      }}
    </Loaded>
  );
}

function Results({ roundId }: { roundId: number }) {
  const { load, reload } = useLoad((signal) => getRatingResults(roundId, signal), "the results", String(roundId));
  return (
    <Loaded load={load} reload={reload} what="the results">
      {(data) => (
        <Card title={`Results of ${data.round.title}`} note={`${data.raters} people rated all ${data.round.items} cases. This shows how far ICD agrees with these people, not that either of them is right.`}>
          {!data.enough_items && <p className="box box--warn" role="status">Only {data.round.items} cases: too few for a statement about ICD. Look at the disagreements, not at the percentages.</p>}
          <StatRow>
            <Stat label="Same level as people" value={percent(data.exact.share)} note={shareNote(data.exact, data.round.items)} />
            <Stat label="At most one level apart" value={percent(data.within_one.share)} note={shareNote(data.within_one, data.round.items)} />
            <Stat label="Weighted kappa, ICD and people" value={figure(data.kappa)} note="1 is full agreement, 0 is chance" />
            <Stat label="Weighted kappa between people" value={figure(data.people_kappa)} note={`Same level in ${percent(data.people_exact)} of pairs`} />
            <Stat label="ICD lower than people" value={data.icd_lower} tone="bad" note="The dangerous side" />
            <Stat label="ICD higher than people" value={data.icd_higher} tone="warn" />
          </StatRow>
          <DataTable
            caption="Each case, largest difference first"
            rows={data.items}
            rowKey={(one) => String(one.number)}
            columns={
              [
                { key: "case", header: "Case", rowHeader: true, renderCell: (one) => <>{one.number}: <Link to={`/incidents/${encodeURIComponent(one.incident_id)}`}>{one.incident_id}</Link></> },
                { key: "icd", header: "ICD", renderCell: (one) => <Badge tone={LEVEL_TONES[one.icd]}>{LEVEL_LABELS[one.icd]}</Badge> },
                { key: "people", header: "People (middle)", renderCell: (one) => <Badge tone={LEVEL_TONES[one.people]}>{LEVEL_LABELS[one.people]}</Badge> },
                { key: "votes", header: "Votes", renderCell: (one) => LEVELS.filter((level) => one.votes[level]).map((level) => `${one.votes[level]} × ${LEVEL_LABELS[level]}`).join(", ") },
                { key: "steps", header: "Difference", renderCell: (one) => (one.steps === 0 ? "None" : `ICD ${Math.abs(one.steps)} ${one.steps < 0 ? "lower" : "higher"}`) },
              ] satisfies DataTableColumn<RatingResult>[]
            }
          />
        </Card>
      )}
    </Loaded>
  );
}

function StartRound({ limits, onDone }: { limits: RoundList; onDone: (next: RoundList) => void }) {
  const { busy, notice, run } = useAction();
  return (
    <Card title="Start a round" note={`ICD picks the newest incidents, the same number of each level where it can. For a useful figure take ${limits.enough_items} or more. Who starts a round cannot rate in it.`}>
      <form
        className="stack"
        onSubmit={(event) => {
          event.preventDefault();
          const text = formText(event.currentTarget);
          const ids = text("ids").split(/[\s,;]+/).filter(Boolean);
          void run(startRound({ title: text("title"), count: Number(text("count")), incident_ids: ids }), "The round is open. Ask at least three people to rate every case.", onDone);
        }}
      >
        <label className="field">Name of the round<input name="title" required maxLength={300} /></label>
        <label className="field">How many incidents?<input name="count" type="number" min={limits.min_items} max={limits.max_items} defaultValue={limits.enough_items} required /></label>
        <label className="field">Or exactly these incident IDs<textarea name="ids" rows={2} /></label>
        <NoticeLine notice={notice} />
        <button type="submit" className="button--primary" disabled={busy}>Start</button>
      </form>
    </Card>
  );
}

/** People judge the same cases without ICD's level; afterwards the two are compared. */
export function BlindRatingPage() {
  const user = useCurrentUser();
  const mayManage = can(user, "soc.manage");
  const mayRate = can(user, "ratings.give");
  const filters = useUrlFilters();
  const open = Number(filters.get("round")) || null;
  const { load, reload, setData } = useLoad(getRounds, "the rounds");
  const { busy, notice, run } = useAction();
  return (
    <section>
      <PageHeader title={PAGE_LABELS.blindRating}>
        Do people agree with ICD's risk levels? At least three people judge the same incidents without seeing ICD's level or each other's. ICD never fills in a rating and never changes its method from the result.
      </PageHeader>
      <NoticeLine notice={notice} />
      <Loaded load={load} reload={reload} what="the rounds">
        {(data) => {
          const round = data.items.find((one) => one.round_id === open);
          return (
            <>
              {data.items.length === 0 ? (
                <Empty title="Nobody has rated yet">Until people have rated, ICD's accuracy is not known.</Empty>
              ) : (
                <DataTable
                  caption="Rounds"
                  rows={data.items}
                  rowKey={(one) => String(one.round_id)}
                  columns={
                    [
                      { key: "title", header: "Round", rowHeader: true, renderCell: (one) => <>{one.title}<span className="cell-note">{one.items} cases, method {one.method}, started by {one.started_by}</span></> },
                      { key: "state", header: "State", renderCell: (one) => <Badge tone={STATES[one.state][0]}>{STATES[one.state][1]}</Badge> },
                      { key: "raters", header: "People who finished", renderCell: (one) => <>{one.finished_raters} of at least {data.min_raters}{one.other_raters > 0 && <span className="cell-note">{one.other_raters} not finished</span>}</> },
                      { key: "mine", header: "Rated by you", renderCell: (one) => `${one.rated_by_me} of ${one.items}` },
                      {
                        key: "act",
                        header: "Action",
                        renderCell: (one) => (
                          <span className="row-actions">
                            {one.state === "open" && mayRate && <button type="button" aria-label={`Rate ${one.title}`} onClick={() => filters.set("round", String(one.round_id))}>{one.may_rate ? "Rate" : "See the cases"}</button>}
                            {one.state === "closed" && <button type="button" aria-label={`Results of ${one.title}`} onClick={() => filters.set("round", String(one.round_id))}>Results</button>}
                            {one.state === "open" && mayManage && <button type="button" disabled={busy || one.finished_raters < data.min_raters} onClick={() => void run(endRound(one.round_id, "close"), "The round is closed.", setData)}>Close it</button>}
                            {one.state === "open" && mayManage && <button type="button" className="button--quiet" disabled={busy} onClick={() => void run(endRound(one.round_id, "cancel"), "The round is cancelled.", setData)}>Cancel it</button>}
                          </span>
                        ),
                      },
                    ] satisfies DataTableColumn<RatingRound>[]
                  }
                />
              )}
              {round?.state === "open" && mayRate && <Sheet roundId={round.round_id} onChange={reload} />}
              {round?.state === "closed" && <Results roundId={round.round_id} />}
              {mayManage && <StartRound limits={data} onDone={setData} />}
            </>
          );
        }}
      </Loaded>
    </section>
  );
}
