import { useState, type FormEvent } from "react";
import type { Verdict } from "../api/c1";
import type { IncidentStatus } from "../api/contracts";
import { closeIncident } from "../api/incidents";
import { reopenIncident } from "../api/soc";
import { can, useCurrentUser } from "../auth/useCurrentUser";
import { reasonOf } from "../hooks/useLoad";
import { VerdictField } from "./CasePanel";

interface Props {
  incidentId: string;
  status: IncidentStatus | undefined;
  verdict: Verdict | null;
  onChanged: () => void;
}

/**
 * The end of an incident. A person confirms that a resolved one is finished and says what it was
 * (T13); a person can also open it again (T18). Nothing closes or reopens by itself.
 */
export function CloseIncident({ incidentId, status, verdict, onChanged }: Props) {
  const current = useCurrentUser();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const mayClose = status === "resolved" && can(current, "incidents.close");
  const mayReopen = (status === "resolved" || status === "closed") && can(current, "cases.work");
  if (!mayClose && !mayReopen) return null;

  const run = (failed: string, action: Promise<unknown>) => {
    setBusy(true);
    setError(null);
    action.then(onChanged, (cause: unknown) => {
      setBusy(false);
      setError(`${failed} ${reasonOf(cause)}`);
    });
  };
  const textOf = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    return { comment: String(data.get("comment") ?? "").trim(), verdict: data.get("verdict") as Verdict };
  };
  return (
    <section className="box" aria-labelledby="close-heading">
      <h2 id="close-heading">{status === "closed" ? "This incident is closed" : "Close this incident"}</h2>
      {mayClose && (
        <form
          onSubmit={(event) => {
            const { comment, verdict: chosen } = textOf(event);
            run("The incident was not closed.", closeIncident(incidentId, comment, chosen));
          }}
        >
          <p>The response is finished. Closing records what the incident was and that a person checked the result.</p>
          <VerdictField verdict={verdict} />
          <label className="field">
            What was found, and what was done
            <textarea name="comment" rows={3} maxLength={2000} required />
          </label>
          <button type="submit" disabled={busy}>
            {busy ? "Closing…" : "Close incident"}
          </button>
        </form>
      )}
      {mayReopen && (
        <details>
          <summary>It is not finished: open it again</summary>
          <form
            onSubmit={(event) => run("The incident was not opened again.", reopenIncident(incidentId, textOf(event).comment))}
          >
            <p>It goes back to a person&apos;s decision. Earlier decisions, actions and notes stay in the history.</p>
            <label className="field">
              Why
              <textarea name="comment" rows={2} maxLength={2000} required />
            </label>
            <button type="submit" disabled={busy}>
              Open it again
            </button>
          </form>
        </details>
      )}
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
    </section>
  );
}
