import { useEffect, useRef, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router";
import {
  createAsset,
  getAssetHistory,
  importAssets,
  listAssets,
  updateAsset,
  type AssetInput,
} from "../api/assets";
import type { Asset, AssetHistory, AssetPage, ImportResult } from "../api/c1";
import { ApiError } from "../api/errors";
import { can, useCurrentUser } from "../auth/useCurrentUser";
import { DataTable, type DataTableColumn } from "../components/DataTable";
import { PageHeader } from "../components/Page";
import { PAGE_LABELS } from "../labels";
import { PageState } from "../components/PageState";
import { Pager } from "../components/Pager";
import { formatLocalDateTime } from "../countdown/clock";
import { BusinessProfileSection, ConfirmRating, ProfileFields } from "./BusinessProfile";
import { impactText, profileFrom } from "./impact";

// The asset register: what each host is for, who owns it, how critical it is and whether it may
// ever be isolated automatically. Everyone signed in reads it; the Risk Owner and the Platform
// Administrator change it.

const PAGE_SIZE = 50;
const ENVIRONMENTS = ["production", "staging", "development", "test", "other"] as const;
const TIERS = ["1 (most critical)", "2", "3", "4 (least critical)"];
type Identifier = Asset["identifiers"][number];

type Load = { kind: "loading" } | { kind: "error"; message: string } | { kind: "ready"; page: AssetPage };
const reasonOf = (cause: unknown) => (cause instanceof ApiError ? cause.message : "Unexpected error.");

const isCurrent = (id: Identifier) => !id.valid_to;
/** The three ways to name an asset, as the form and the CSV file have them. */
const NAMES = {
  hostnames: (id: Identifier) => id.kind === "hostname",
  fixed_ips: (id: Identifier) => id.kind === "ip" && id.fixed === true,
  dynamic_ips: (id: Identifier) => id.kind === "ip" && id.fixed !== true,
};
const namesOf = (asset: Asset | null, kind: keyof typeof NAMES) =>
  (asset?.identifiers ?? []).filter((id) => isCurrent(id) && NAMES[kind](id)).map((id) => id.value);

/** Typed names become identifiers. A name that stays keeps its dates; one that was taken out ends now. */
function identifiersFrom(data: FormData, asset: Asset | null): Identifier[] {
  const known = asset?.identifiers ?? [];
  const typed = (Object.keys(NAMES) as (keyof typeof NAMES)[]).flatMap((kind) =>
    String(data.get(kind) ?? "")
      .split(/[\s,;]+/)
      .filter(Boolean)
      .map((value): Identifier => {
        const same = known.find((id) => isCurrent(id) && NAMES[kind](id) && id.value === value.toLowerCase());
        return same ?? { kind: kind === "hostnames" ? "hostname" : "ip", value, fixed: kind !== "dynamic_ips" };
      }),
  );
  const now = new Date().toISOString();
  const past = known
    .filter((id) => !typed.includes(id))
    .map((id) => (isCurrent(id) ? { ...id, valid_to: now } : id));
  return [...typed, ...past];
}

const minutes = (data: FormData, name: string) => {
  const text = String(data.get(name) ?? "").trim();
  return text === "" ? null : Number(text);
};

export function AssetsPage() {
  const user = useCurrentUser();
  const mayWrite = can(user, "assets.write");
  const mayConfirm = can(user, "assets.confirm");
  const [params, setParams] = useSearchParams();
  const q = params.get("q") ?? "";
  const tier = params.get("tier") ?? "";
  const offset = Math.max(0, Number(params.get("offset")) || 0);
  const [load, setLoad] = useState<Load>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [open, setOpen] = useState<{ asset: Asset | null; view: "form" | "history" | "confirm" } | null>(null);
  const [saved, setSaved] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    listAssets({ q, tier, limit: PAGE_SIZE, offset }, controller.signal).then(
      (page) => setLoad({ kind: "ready", page }),
      (cause: unknown) => {
        if (!controller.signal.aborted) setLoad({ kind: "error", message: `Could not load the assets. ${reasonOf(cause)}` });
      },
    );
    return () => controller.abort();
  }, [q, tier, offset, attempt]);

  const reload = () => setAttempt((value) => value + 1);
  const setParam = (name: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(name, value);
    else next.delete(name);
    if (name !== "offset") next.delete("offset");
    setParams(next, { replace: true });
  };
  const finish = (text: string) => {
    setOpen(null);
    setSaved(text);
    reload();
  };

  return (
    <section>
      <PageHeader title={PAGE_LABELS.assets}>
        What ICD protects, and how much it matters to the business. The impact that the Risk Owner confirms
        sets the risk of an incident, and a protected asset is never isolated automatically.
      </PageHeader>
      {saved && (
        <p className="note" role="status">
          {saved}
        </p>
      )}

      <BusinessProfileSection attempt={attempt} mayWrite={mayWrite} onSaved={finish} />

      <div className="filters">
        <form
          role="search"
          aria-label="Find an asset"
          onSubmit={(event) => {
            event.preventDefault();
            setParam("q", String(new FormData(event.currentTarget).get("q") ?? "").trim());
          }}
        >
          <label>
            Name, owner or function <input key={q} name="q" type="search" defaultValue={q} />
          </label>{" "}
          <button type="submit">Find</button>
        </form>
        <label>
          Tier{" "}
          <select value={tier} onChange={(event) => setParam("tier", event.target.value)}>
            <option value="">All</option>
            {TIERS.map((text, index) => (
              <option key={text} value={index + 1}>
                {text}
              </option>
            ))}
          </select>
        </label>
        {mayWrite && (
          <button type="button" onClick={() => setOpen({ asset: null, view: "form" })}>
            Add an asset
          </button>
        )}
      </div>

      {open?.view === "form" && (
        <AssetForm key={open.asset?.asset_id ?? ""} asset={open.asset} onSaved={finish} onCancel={() => setOpen(null)} />
      )}
      {open?.view === "confirm" && open.asset && (
        <ConfirmRating key={open.asset.asset_id} asset={open.asset} onSaved={finish} onCancel={() => setOpen(null)} />
      )}
      {open?.view === "history" && open.asset && (
        <History key={open.asset.asset_id} assetId={open.asset.asset_id} onClose={() => setOpen(null)} />
      )}

      {load.kind === "loading" && <PageState kind="loading" message="Loading the assets…" />}
      {load.kind === "error" && <PageState kind="error" message={load.message} onRetry={reload} />}
      {load.kind === "ready" && load.page.total === 0 && (
        <PageState
          kind="empty"
          message={
            q || tier
              ? "No assets match."
              : "The register is empty. Until an asset is registered, ICD assumes the worst about it and never isolates it automatically."
          }
        />
      )}
      {load.kind === "ready" && load.page.items.length > 0 && (
        <DataTable
          caption="Assets"
          rows={load.page.items}
          rowKey={(asset) => asset.asset_id}
          columns={
            [
              { key: "id", header: "Asset", rowHeader: true, renderCell: (a) => <span className="mono">{a.asset_id}</span> },
              { key: "tier", header: "Tier", renderCell: (a) => a.criticality_tier },
              { key: "impact", header: "Business impact", renderCell: (a) => impactText(a) },
              { key: "service", header: "Service", renderCell: (a) => a.profile?.service ?? "-" },
              { key: "protected", header: "Protected", renderCell: (a) => (a.protected ? "Yes" : "No") },
              { key: "function", header: "Business function", renderCell: (a) => a.business_function },
              { key: "owner", header: "Owner", renderCell: (a) => a.owner },
              { key: "environment", header: "Environment", renderCell: (a) => a.environment },
              {
                key: "names",
                header: "Host names and addresses",
                renderCell: (a) => (
                  <span className="mono">
                    {a.identifiers
                      .filter(isCurrent)
                      .map((id) => (id.kind === "ip" && !id.fixed ? `${id.value} (may change)` : id.value))
                      .join(", ") || "-"}
                  </span>
                ),
              },
              {
                key: "actions",
                header: "Actions",
                renderCell: (asset) => (
                  <span className="row-actions">
                    {mayWrite && (
                      <button type="button" aria-label={`Edit ${asset.asset_id}`} onClick={() => setOpen({ asset, view: "form" })}>
                        Edit
                      </button>
                    )}
                    {mayConfirm && (asset.rating_status === "unconfirmed" || asset.rating_status === "changed") && (
                      <button
                        type="button"
                        aria-label={`Confirm the impact of ${asset.asset_id}`}
                        onClick={() => setOpen({ asset, view: "confirm" })}
                      >
                        Confirm
                      </button>
                    )}
                    <button
                      type="button"
                      aria-label={`History of ${asset.asset_id}`}
                      onClick={() => setOpen({ asset, view: "history" })}
                    >
                      History
                    </button>
                  </span>
                ),
              },
            ] satisfies DataTableColumn<Asset>[]
          }
        />
      )}
      {load.kind === "ready" && (
        <Pager
          total={load.page.total}
          limit={PAGE_SIZE}
          offset={offset}
          what="assets"
          onOffset={(value) => setParam("offset", value ? String(value) : "")}
        />
      )}
      {mayWrite && <Import onImported={finish} />}
    </section>
  );
}

function AssetForm({ asset, onSaved, onCancel }: { asset: Asset | null; onSaved: (text: string) => void; onCancel: () => void }) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [hasProfile, setHasProfile] = useState(asset === null || Boolean(asset.profile));

  const onSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const text = (name: string) => String(data.get(name) ?? "").trim();
    const [first, ...others] = identifiersFrom(data, asset);
    if (!first || !isCurrent(first)) {
      setError("Give at least one host name or address, so events can be matched to the asset.");
      return;
    }
    const input: AssetInput = {
      asset_id: asset?.asset_id ?? text("asset_id"),
      owner: text("owner"),
      business_function: text("business_function"),
      criticality_tier: Number(text("criticality_tier")),
      environment: text("environment") as Asset["environment"],
      protected: data.get("protected") !== null,
      recovery_time_minutes: minutes(data, "recovery_time_minutes"),
      recovery_point_minutes: minutes(data, "recovery_point_minutes"),
      profile: hasProfile ? profileFrom(data) : null,
      identifiers: [first, ...others],
    };
    setBusy(true);
    setError(null);
    (asset ? updateAsset(input, asset.version) : createAsset(input)).then(
      () => onSaved(`${input.asset_id} saved. It counts for incidents scored from now on; stored scores keep the register they used.`),
      (cause: unknown) => {
        setBusy(false);
        setError(reasonOf(cause));
      },
    );
  };

  return (
    <form className="box form-grid" onSubmit={onSubmit} aria-labelledby="asset-form">
      <h2 id="asset-form">{asset ? `Edit ${asset.asset_id}` : "Add an asset"}</h2>
      {!asset && (
        <label className="field">
          Asset ID
          <input name="asset_id" required pattern="[A-Za-z0-9][A-Za-z0-9._\-]{0,127}" autoFocus spellCheck={false} />
        </label>
      )}
      <label className="field">
        Owner
        <input name="owner" required maxLength={200} defaultValue={asset?.owner} />
      </label>
      <label className="field">
        Business function
        <input name="business_function" required maxLength={200} defaultValue={asset?.business_function} />
      </label>
      <label className="field">
        Criticality tier
        <select name="criticality_tier" defaultValue={asset?.criticality_tier ?? ""} required>
          <option value="" disabled>
            Choose
          </option>
          {TIERS.map((text, index) => (
            <option key={text} value={index + 1}>
              {text}
            </option>
          ))}
        </select>
      </label>
      <label className="field">
        Environment
        <select name="environment" defaultValue={asset?.environment ?? "production"}>
          {ENVIRONMENTS.map((value) => (
            <option key={value}>{value}</option>
          ))}
        </select>
      </label>
      <label className="field">
        Recovery time, RTO (minutes)
        <input name="recovery_time_minutes" type="number" min={0} required={hasProfile} defaultValue={asset?.recovery_time_minutes ?? ""} />
      </label>
      <label className="field">
        Recovery point, RPO (minutes)
        <input name="recovery_point_minutes" type="number" min={0} required={hasProfile} defaultValue={asset?.recovery_point_minutes ?? ""} />
      </label>
      <label className="field">
        Host names
        <input name="hostnames" defaultValue={namesOf(asset, "hostnames").join(", ")} spellCheck={false} />
      </label>
      <label className="field">
        Fixed addresses
        <input name="fixed_ips" defaultValue={namesOf(asset, "fixed_ips").join(", ")} spellCheck={false} />
      </label>
      <label className="field">
        Addresses that may change (DHCP)
        <input name="dynamic_ips" defaultValue={namesOf(asset, "dynamic_ips").join(", ")} spellCheck={false} />
      </label>
      <label className="field field--check">
        <input name="protected" type="checkbox" defaultChecked={asset?.protected} /> Protected: never isolated, blocked or
        disabled automatically
      </label>
      <label className="field field--check">
        <input type="checkbox" checked={hasProfile} onChange={(event) => setHasProfile(event.target.checked)} /> Has a business
        profile: the facts that decide its impact and tier
      </label>
      {hasProfile && <ProfileFields profile={asset?.profile ?? null} />}
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      <span className="row-actions">
        <button type="submit" disabled={busy}>
          {busy ? "Saving…" : "Save"}
        </button>
        <button type="button" onClick={onCancel}>
          Cancel
        </button>
      </span>
    </form>
  );
}

function History({ assetId, onClose }: { assetId: string; onClose: () => void }) {
  const [state, setState] = useState<{ items?: AssetHistory["items"]; error?: string }>({});
  useEffect(() => {
    const controller = new AbortController();
    getAssetHistory(assetId, controller.signal).then(
      ({ items }) => setState({ items }),
      (cause: unknown) => {
        if (!controller.signal.aborted) setState({ error: reasonOf(cause) });
      },
    );
    return () => controller.abort();
  }, [assetId]);
  return (
    <section className="box" aria-labelledby="asset-history">
      <h2 id="asset-history">History of {assetId}</h2>
      {state.error && <PageState kind="error" message={state.error} />}
      {!state.items && !state.error && <PageState kind="loading" message="Loading the history…" />}
      <ul>
        {state.items?.map((revision) => (
          <li key={revision.version}>
            Version {revision.version}: {formatLocalDateTime(revision.changed_at)} by {revision.changed_by} ({revision.source}
            ). Tier {String(revision.asset.criticality_tier)}, owner {String(revision.asset.owner)},{" "}
            {revision.asset.protected ? "protected" : "not protected"}.
          </li>
        ))}
      </ul>
      <button type="button" onClick={onClose}>
        Close
      </button>
    </section>
  );
}

const CSV_COLUMNS =
  "asset_id, owner, business_function, criticality_tier, environment, protected, recovery_time_minutes, recovery_point_minutes, hostnames, fixed_ips, dynamic_ips";
const PROFILE_COLUMNS =
  "service, data_class, integrity, catch_up_minutes, max_downtime_minutes, copy_interval_minutes, depends_on, standards";

/** The file is always checked first; only a file with no problem can be imported. */
function Import({ onImported }: { onImported: (text: string) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const run = (chosen: File, dryRun: boolean) => {
    setBusy(true);
    setError(null);
    importAssets(chosen, dryRun)
      .then(
        (answer) => {
          if (!answer.applied) return setResult(answer);
          setFile(null);
          setResult(null);
          if (input.current) input.current.value = "";
          onImported(`Imported: ${answer.created} new, ${answer.updated} changed, ${answer.unchanged} unchanged.`);
        },
        (cause: unknown) => setError(reasonOf(cause)),
      )
      .finally(() => setBusy(false));
  };

  return (
    <section className="box" aria-labelledby="asset-import">
      <h2 id="asset-import">Import a CSV file</h2>
      <p className="muted">
        Columns: {CSV_COLUMNS}. For a business profile also: {PROFILE_COLUMNS}. Separate several values with a semicolon. An asset that is already registered is updated;
        nothing is ever deleted.
      </p>
      <input
        ref={input}
        type="file"
        accept=".csv,text/csv"
        aria-label="CSV file"
        disabled={busy}
        onChange={(event) => {
          const chosen = event.target.files?.[0] ?? null;
          setFile(chosen);
          setResult(null);
          setError(null);
          if (chosen) run(chosen, true);
        }}
      />
      {busy && <p role="status">Working…</p>}
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      {result && result.problems.length > 0 && (
        <div className="form-error" role="alert">
          <p>Nothing was imported. Correct these lines and choose the file again:</p>
          <ul>
            {result.problems.map((problem) => (
              <li key={`${problem.line}-${problem.message}`}>
                Line {problem.line}: {problem.message}
              </li>
            ))}
          </ul>
        </div>
      )}
      {result && result.problems.length === 0 && file && (
        <p role="status">
          Checked: {result.created} new, {result.updated} to change, {result.unchanged} unchanged.{" "}
          <button type="button" disabled={busy} onClick={() => run(file, false)}>
            Import now
          </button>
        </p>
      )}
    </section>
  );
}
