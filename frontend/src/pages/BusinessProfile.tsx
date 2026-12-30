import { useEffect, useState, type FormEvent } from "react";
import { confirmRating, getBusinessOverview, saveCompany, type CompanyInput } from "../api/assets";
import type { Asset, BusinessOverview } from "../api/c1";
import { ApiError } from "../api/errors";
import { PageState } from "../components/PageState";
import { DATA_LABELS, LEVEL_LABELS, type Profile } from "./impact";

// The business side of the asset register: the company, its services, the facts behind an asset's
// impact, and the Risk Owner's confirmation. The impact itself is worked out by the server.

const reasonOf = (cause: unknown) => (cause instanceof ApiError ? cause.message : "Unexpected error.");

function Choice({ name, label, options, value }: { name: string; label: string; options: Record<string, string>; value?: string }) {
  return (
    <label className="field">
      {label}
      <select name={name} defaultValue={value ?? ""} required>
        <option value="" disabled>
          Choose
        </option>
        {Object.entries(options).map(([key, text]) => (
          <option key={key} value={key}>
            {text}
          </option>
        ))}
      </select>
    </label>
  );
}

function Minutes({ name, label, value, min = 0 }: { name: string; label: string; value?: number; min?: number }) {
  return (
    <label className="field">
      {label}
      <input name={name} type="number" min={min} required defaultValue={value ?? ""} />
    </label>
  );
}

export function ProfileFields({ profile }: { profile: Profile | null }) {
  return (
    <>
      <p className="muted field--check">
        The impact is the highest of confidentiality (from the data), integrity and availability (from the maximum downtime). It
        decides the tier, and a tier that does not match is refused.
      </p>
      <label className="field">
        Business service
        <input name="service" required maxLength={200} defaultValue={profile?.service} />
      </label>
      <Choice name="data_class" label="Most sensitive data" options={DATA_LABELS} value={profile?.data_class} />
      <Choice name="integrity" label="Damage if the data is wrong" options={LEVEL_LABELS} value={profile?.integrity} />
      <Minutes name="catch_up_minutes" label="Catch-up time, WRT (minutes)" value={profile?.catch_up_minutes} />
      <Minutes name="max_downtime_minutes" label="Maximum downtime, MTD (minutes)" value={profile?.max_downtime_minutes} min={1} />
      <Minutes name="copy_interval_minutes" label="Data is copied every (minutes)" value={profile?.copy_interval_minutes} />
      <label className="field">
        Needs these assets
        <input name="depends_on" defaultValue={profile?.depends_on?.join(", ")} spellCheck={false} />
      </label>
      <label className="field">
        Standards that apply
        <input name="standards" defaultValue={profile?.standards?.join(", ")} />
      </label>
    </>
  );
}

export function ConfirmRating({ asset, onSaved, onCancel }: { asset: Asset; onSaved: (text: string) => void; onCancel: () => void }) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const { rating, confirmation, profile } = asset;
  if (!rating || !profile) return null;

  const onSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    confirmRating(asset.asset_id, asset.version, String(new FormData(event.currentTarget).get("note")).trim()).then(
      () => onSaved(`The impact of ${asset.asset_id} is confirmed.`),
      (cause: unknown) => {
        setBusy(false);
        setError(reasonOf(cause));
      },
    );
  };

  return (
    <form className="box" onSubmit={onSubmit} aria-labelledby="confirm-rating">
      <h2 id="confirm-rating">Confirm the impact of {asset.asset_id}</h2>
      <p>
        <strong>
          {LEVEL_LABELS[rating.impact]} impact, tier {rating.tier}.
        </strong>{" "}
        {asset.business_function}, part of {profile.service}.
      </p>
      <ul>
        <li>
          Confidentiality: {LEVEL_LABELS[rating.confidentiality]} ({DATA_LABELS[profile.data_class]})
        </li>
        <li>Integrity: {LEVEL_LABELS[rating.integrity]}</li>
        <li>
          Availability: {LEVEL_LABELS[rating.availability]} (at most {profile.max_downtime_minutes.toLocaleString()} minutes down)
        </li>
        {confirmation && (
          <li>
            Confirmed before: {LEVEL_LABELS[confirmation.rating.impact]}, tier {confirmation.rating.tier}, by{" "}
            {confirmation.confirmed_by}
          </li>
        )}
      </ul>
      <label className="field">
        Why is this right?
        <textarea name="note" required minLength={3} maxLength={1000} rows={2} />
      </label>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      <span className="row-actions">
        <button type="submit" disabled={busy}>
          {busy ? "Saving…" : "Confirm"}
        </button>
        <button type="button" onClick={onCancel}>
          Cancel
        </button>
      </span>
    </form>
  );
}

export function BusinessProfileSection({ attempt, mayWrite, onSaved }: { attempt: number; mayWrite: boolean; onSaved: (text: string) => void }) {
  const [state, setState] = useState<{ overview?: BusinessOverview; error?: string }>({});
  const [editing, setEditing] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    getBusinessOverview(controller.signal).then(
      (overview) => setState({ overview }),
      (cause: unknown) => {
        if (!controller.signal.aborted) setState({ error: `Could not load the company. ${reasonOf(cause)}` });
      },
    );
    return () => controller.abort();
  }, [attempt]);

  if (state.error) return <PageState kind="error" message={state.error} />;
  if (!state.overview) return null;
  const { company, services, without_profile, waiting_for_confirmation, single_points_of_failure } = state.overview;
  const todo = [
    { text: "Waiting for the Risk Owner", ids: waiting_for_confirmation },
    { text: "Without a business profile", ids: without_profile },
    { text: "Two or more assets stop when one of these stops", ids: single_points_of_failure },
  ].filter(({ ids }) => ids.length > 0);

  return (
    <section className="box" aria-labelledby="business-profile">
      <h2 id="business-profile">{company?.name ?? "The company"}</h2>
      {company ? (
        <p>
          {company.sector}, {company.size} size.
        </p>
      ) : (
        <p className="muted">The company is not described yet.</p>
      )}
      {services.length > 0 && (
        <div className="data-table-wrap">
          <table className="table data-table">
            <caption className="sr-only">Services</caption>
            <thead>
              <tr>
                <th scope="col">Service</th>
                <th scope="col">Highest impact</th>
                <th scope="col">Assets</th>
              </tr>
            </thead>
            <tbody>
              {services.map((service) => (
                <tr key={service.service}>
                  <th scope="row">{service.service}</th>
                  <td>{LEVEL_LABELS[service.impact]}</td>
                  <td>{service.assets.map((asset) => asset.business_function).join(", ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {todo.length > 0 && (
        <ul>
          {todo.map(({ text, ids }) => (
            <li key={text}>
              {text}: <span className="mono">{ids.slice(0, 20).join(", ")}</span>
              {ids.length > 20 && ` and ${ids.length - 20} more`}
            </li>
          ))}
        </ul>
      )}
      {mayWrite && !editing && (
        <button type="button" onClick={() => setEditing(true)}>
          {company ? "Edit the company" : "Describe the company"}
        </button>
      )}
      {editing && (
        <CompanyForm
          company={company}
          onCancel={() => setEditing(false)}
          onSaved={() => {
            setEditing(false);
            onSaved("The company is saved.");
          }}
        />
      )}
    </section>
  );
}

function CompanyForm({ company, onSaved, onCancel }: { company: BusinessOverview["company"]; onSaved: () => void; onCancel: () => void }) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const onSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    saveCompany({
      name: String(data.get("name")).trim(),
      sector: String(data.get("sector")).trim(),
      size: String(data.get("size")) as CompanyInput["size"],
    }).then(onSaved, (cause: unknown) => {
      setBusy(false);
      setError(reasonOf(cause));
    });
  };
  return (
    <form className="form-grid" onSubmit={onSubmit} aria-label="The company">
      <label className="field">
        Company name
        <input name="name" required maxLength={200} defaultValue={company?.name} />
      </label>
      <label className="field">
        Sector
        <input name="sector" required maxLength={200} defaultValue={company?.sector} />
      </label>
      <Choice name="size" label="Size" options={{ small: "Small", medium: "Medium", large: "Large" }} value={company?.size} />
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      <span className="row-actions">
        <button type="submit" disabled={busy}>
          {busy ? "Saving…" : "Save the company"}
        </button>
        <button type="button" onClick={onCancel}>
          Cancel
        </button>
      </span>
    </form>
  );
}
