import { useState, type FormEvent } from "react";
import type { CaseFile, Verdict } from "../api/c1";
import type { IncidentStatus } from "../api/contracts";
import { addNote, assignCase, getCase, getCaseOwners, recordVerdict } from "../api/soc";
import { can, useCurrentUser } from "../auth/useCurrentUser";
import { VerdictText } from "../components/AlertChips";
import { PageState } from "../components/PageState";
import { formatLocalDateTime } from "../countdown/clock";
import { reasonOf, useLoad } from "../hooks/useLoad";
import { ROLE_LABELS, VERDICT_HELP, VERDICT_LABELS } from "../labels";

// Who works on the incident, what they noted and what it turned out to be. The server checks every
// change: it refuses a new owner when somebody else was faster, and a note can never be changed.

export function CasePanel({ incidentId, status, onChanged }: { incidentId: string; status?: IncidentStatus; onChanged: () => void }) {
  const current = useCurrentUser();
  const mayWork = can(current, "cases.work");
  const { load, reload, setData } = useLoad((signal) => getCase(incidentId, signal), "the case", incidentId);
  const owners = useLoad((signal) => (mayWork ? getCaseOwners(signal) : Promise.resolve({ items: [] })), "the people", String(mayWork));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (load.kind !== "ready") {
    return (
      <section className="box" aria-labelledby="case-heading">
        <h2 id="case-heading">Case</h2>
        {load.kind === "loading" ? (
          <PageState kind="loading" message="Loading the case…" />
        ) : (
          <PageState kind="error" message={load.message} onRetry={reload} />
        )}
      </section>
    );
  }

  const file = load.data;
  const closed = status === "closed";
  const editable = mayWork && !closed;
  /** Runs one change; on success shows the server's answer, otherwise its reason. */
  const change = (what: string, action: Promise<CaseFile>, done?: () => void) => {
    setBusy(true);
    setError(null);
    action
      .then(
        (next) => {
          setData(next);
          done?.();
          onChanged();
        },
        (cause: unknown) => {
          setError(`${what} ${reasonOf(cause)}`);
          reload();
        },
      )
      .finally(() => setBusy(false));
  };
  const me = current.kind === "known" ? current.user : null;
  const people = owners.load.kind === "ready" ? owners.load.data.items : [];
  const choices = [...new Set([...(me ? [me] : []), ...people, ...(file.assignee ? [file.assignee] : [])])];

  return (
    <section className="box case" aria-labelledby="case-heading">
      <h2 id="case-heading">Case</h2>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}

      <div className="case__row">
        <h3>Owner</h3>
        {editable ? (
          <>
            <label>
              <span className="sr-only">Owner</span>
              <select
                value={file.assignee ?? ""}
                disabled={busy}
                onChange={(event) =>
                  change("The owner was not changed.", assignCase(incidentId, event.target.value || null, file.assignee))
                }
              >
                <option value="">Nobody</option>
                {choices.map((name) => (
                  <option key={name} value={name}>
                    {name === me ? `${name} (you)` : name}
                  </option>
                ))}
              </select>
            </label>
            {me && file.assignee !== me && (
              <button
                type="button"
                disabled={busy}
                onClick={() => change("The owner was not changed.", assignCase(incidentId, me, file.assignee))}
              >
                Assign to me
              </button>
            )}
          </>
        ) : (
          <p>{file.assignee ?? "Nobody"}</p>
        )}
      </div>

      <div className="case__row">
        <h3>Verdict</h3>
        <p>
          <VerdictText verdict={file.verdict} />
          {file.verdict && file.verdict_at && (
            <span className="cell-note">
              {file.verdict_reason} ({file.verdict_by}, {formatLocalDateTime(file.verdict_at)})
            </span>
          )}
        </p>
        {editable && (
          <details>
            <summary>{file.verdict ? "Change the verdict" : "Record a verdict"}</summary>
            <form
              onSubmit={(event: FormEvent<HTMLFormElement>) => {
                event.preventDefault();
                const data = new FormData(event.currentTarget);
                change(
                  "The verdict was not recorded.",
                  recordVerdict(incidentId, data.get("verdict") as Verdict, String(data.get("reason") ?? "").trim()),
                );
              }}
            >
              <VerdictField verdict={file.verdict} />
              <label className="field">
                Why
                <textarea name="reason" rows={2} maxLength={2000} required />
              </label>
              <button type="submit" disabled={busy}>
                Record the verdict
              </button>
            </form>
          </details>
        )}
      </div>

      <div className="case__row">
        <h3>Notes ({file.notes.length})</h3>
        {file.notes.length === 0 && <p className="muted">No notes yet.</p>}
        <ol className="notes">
          {file.notes.map((note) => (
            <li key={note.note_id}>
              <p className="notes__head">
                <strong>{note.author}</strong> <span className="muted">{ROLE_LABELS[note.author_role]}</span>{" "}
                <time dateTime={note.created_at}>{formatLocalDateTime(note.created_at)}</time>
              </p>
              <p className="notes__body">{note.body}</p>
            </li>
          ))}
        </ol>
        {mayWork && (
          <form
            onSubmit={(event: FormEvent<HTMLFormElement>) => {
              event.preventDefault();
              const form = event.currentTarget;
              const body = String(new FormData(form).get("body") ?? "").trim();
              if (body) change("The note was not saved.", addNote(incidentId, body), () => form.reset());
            }}
          >
            <label className="field">
              Add a note
              <textarea name="body" rows={3} maxLength={5000} required />
            </label>
            <button type="submit" disabled={busy}>
              Save the note
            </button>
            <p className="muted">A saved note cannot be changed or deleted.</p>
          </form>
        )}
      </div>
    </section>
  );
}

export function VerdictField({ verdict }: { verdict: Verdict | null }) {
  return (
    <label className="field">
      What it turned out to be
      <select name="verdict" defaultValue={verdict ?? ""} required>
        <option value="" disabled>
          Choose a verdict
        </option>
        {(Object.keys(VERDICT_LABELS) as Verdict[]).map((value) => (
          <option key={value} value={value}>
            {VERDICT_LABELS[value]}: {VERDICT_HELP[value]}
          </option>
        ))}
      </select>
    </label>
  );
}
