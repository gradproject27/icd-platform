import { useState } from "react";
import { Link } from "react-router";
import type { ContractCheck, SiteAdvice, VagueClause } from "../../api/c1";
import { checkContract, getRecoverySites } from "../../api/grc";
import { DataTable, type DataTableColumn } from "../../components/DataTable";
import { minutesText } from "../../components/duration";
import { Badge, Card, Loaded, NoticeLine } from "../../components/Page";
import { formText, useAction } from "../../hooks/useAction";
import { useLoad } from "../../hooks/useLoad";
import { SITES } from "./words";

type Site = SiteAdvice["site"];

function Sites() {
  const [limit, setLimit] = useState<Site>("mirrored");
  const { load, reload } = useLoad((signal) => getRecoverySites(limit, signal), "the recovery sites", limit);
  return (
    <Card title="Where would each asset recover?" note="By fixed limits on the longest downtime and on the data that may be lost. ICD knows no prices.">
      <label className="field">The best site your budget reaches<select value={limit} onChange={(event) => setLimit(event.target.value as Site)}>{(Object.keys(SITES) as Site[]).map((key) => <option key={key} value={key}>{SITES[key]}</option>)}</select></label>
      <Loaded load={load} reload={reload} what="the recovery sites">
        {(data) => (
          <>
            <DataTable
              caption="Recovery site of each asset"
              rows={data.items}
              rowKey={(one) => one.asset_id}
              columns={
                [
                  { key: "asset", header: "Asset", rowHeader: true, renderCell: (one) => <><Link to={`/assets?q=${encodeURIComponent(one.asset_id)}`}>{one.asset_id}</Link><span className="cell-note">{one.business_function}</span></> },
                  { key: "down", header: "Longest downtime", renderCell: (one) => minutesText(one.max_downtime_minutes) },
                  { key: "site", header: "Needs", renderCell: (one) => <><Badge tone={one.affordable ? "ok" : "bad"}>{SITES[one.site]}</Badge>{one.shared && <span className="cell-note">A site shared with other companies is enough</span>}</> },
                  { key: "why", header: "Why", renderCell: (one) => <>{one.reason}{one.problem && <span className="cell-note">{one.problem}</span>}</> },
                ] satisfies DataTableColumn<SiteAdvice>[]
              }
            />
            <dl className="stacked-list">{(Object.keys(SITES) as Site[]).map((key) => <div key={key}><dt>{SITES[key]}</dt><dd>{data.sites[key]}</dd></div>)}</dl>
            {data.without_profile.length > 0 && <p className="muted">Without a business profile, so without advice: {data.without_profile.join(", ")}</p>}
          </>
        )}
      </Loaded>
    </Card>
  );
}

function Contract() {
  const { busy, notice, run } = useAction();
  const [found, setFound] = useState<ContractCheck | null>(null);
  return (
    <Card title="Check the contract of a supplier" note="Paste the text in English. ICD looks for vague words and for promises that are missing. The text is not stored, and this is no legal advice.">
      <form
        className="stack"
        onSubmit={(event) => {
          event.preventDefault();
          void run(checkContract(formText(event.currentTarget)("text")), (next) => `${next.vague.length} vague places, ${next.missing.length} missing promises.`, setFound);
        }}
      >
        <label className="field">Text of the contract<textarea name="text" rows={8} maxLength={200000} required /></label>
        <NoticeLine notice={notice} />
        <button type="submit" className="button--primary" disabled={busy}>Check</button>
      </form>
      {found && (
        <>
          {found.missing.length > 0 && <><h3>Not found</h3><ul>{found.missing.map((one) => <li key={one.what}><strong>{one.what}</strong>. {one.why}</li>)}</ul></>}
          {found.found.length > 0 && <p>Found, so read whether it is enough: {found.found.join(", ")}.</p>}
          {found.vague.length > 0 && (
            <DataTable
              caption="Vague places"
              rows={found.vague}
              rowKey={(one) => `${one.line}-${one.words}-${one.sentence}`}
              columns={
                [
                  { key: "line", header: "Line", renderCell: (one) => one.line },
                  { key: "words", header: "Words", rowHeader: true, renderCell: (one) => <>“{one.words}”<span className="cell-note">{one.sentence}</span></> },
                  { key: "why", header: "Problem", renderCell: (one) => one.why },
                  { key: "better", header: "Ask for", renderCell: (one) => one.better },
                ] satisfies DataTableColumn<VagueClause>[]
              }
            />
          )}
        </>
      )}
    </Card>
  );
}

export const RecoveryTab = () => <><Sites /><Contract /></>;
