import { useState, type FormEvent } from "react";
import type { IncidentStatus } from "../api/contracts";
import { ApiError } from "../api/errors";
import { closeIncident } from "../api/incidents";
import { can, useCurrentUser } from "../auth/useCurrentUser";

/** A person confirms that a resolved incident is finished (T13). Nothing closes by itself. */
export function CloseIncident({
  incidentId,
  status,
  onClosed,
}: {
  incidentId: string;
  status: IncidentStatus | undefined;
  onClosed: () => void;
}) {
  const allowed = can(useCurrentUser(), "incidents.close");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (status !== "resolved" || !allowed) return null;

  const onSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const comment = String(new FormData(event.currentTarget).get("comment") ?? "").trim();
    setBusy(true);
    setError(null);
    closeIncident(incidentId, comment).then(onClosed, (cause: unknown) => {
      setBusy(false);
      setError(`The incident was not closed. ${cause instanceof ApiError ? cause.message : "Unexpected error."}`);
    });
  };
  return (
    <form className="box" onSubmit={onSubmit} aria-labelledby="close-heading">
      <h2 id="close-heading">Close this incident</h2>
      <p>The response is finished. Closing records that a person checked the result.</p>
      <label className="field">
        What was found, and what was done
        <textarea name="comment" rows={3} maxLength={2000} required />
      </label>
      <button type="submit" disabled={busy}>
        {busy ? "Closing…" : "Close incident"}
      </button>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
    </form>
  );
}
