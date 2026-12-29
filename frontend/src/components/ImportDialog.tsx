import { useState, type ReactNode } from "react";
import type { ImportProblem } from "../api/c1";
import { useAction } from "../hooks/useAction";
import { Dialog } from "../shell/Dialog";
import { NoticeLine } from "./Page";

type Outcome = { applied: boolean; created: number; problems: ImportProblem[] };

/** Checks a list first and shows what is wrong with it; only then can it be imported. */
export function ImportDialog<T extends Outcome>({ title, help, send, summary, onClose, onDone }: {
  title: string;
  help: ReactNode;
  send: (file: File, source: string, dryRun: boolean) => Promise<T>;
  summary: (outcome: T) => string;
  onClose: () => void;
  onDone: () => void;
}) {
  const { busy, notice, run } = useAction();
  const [file, setFile] = useState<File | null>(null);
  const [source, setSource] = useState("");
  const [checked, setChecked] = useState<T | null>(null);
  const [imported, setImported] = useState(false);
  const usable = checked !== null && checked.problems.length === 0;
  // The dialog stays to say what was imported; the list behind it is read again when it closes.
  const close = imported ? onDone : onClose;
  return (
    <Dialog title={title} onClose={close}>
      <form
        className="stack"
        onSubmit={(event) => {
          event.preventDefault();
          if (!file || imported) return;
          if (usable) void run(send(file, source, false), summary, () => setImported(true));
          else void run(send(file, source, true), (answer) => (answer.problems.length ? "The list has problems. Nothing was imported." : `The list is good. ${summary(answer)}`), setChecked);
        }}
      >
        <div>{help}</div>
        <label className="field">
          File
          <input
            type="file"
            accept=".csv,.txt,text/csv,text/plain"
            required
            onChange={(event) => {
              setFile(event.target.files?.[0] ?? null);
              setChecked(null);
            }}
          />
        </label>
        <label className="field">
          Where the list comes from
          <input
            value={source}
            maxLength={120}
            required
            onChange={(event) => {
              setSource(event.target.value);
              setChecked(null);
            }}
          />
        </label>
        <NoticeLine notice={notice} />
        {checked && checked.problems.length > 0 && (
          <ul className="plain-list" aria-label="Problems">
            {checked.problems.slice(0, 20).map((problem) => <li key={`${problem.line}|${problem.message}`}>Line {problem.line}: {problem.message}</li>)}
            {checked.problems.length > 20 && <li>and {checked.problems.length - 20} more</li>}
          </ul>
        )}
        <div className="row-actions">
          {!imported && <button type="submit" className="button--primary" disabled={busy || !file}>{usable ? "Import it" : "Check the list"}</button>}
          <button type="button" onClick={close}>Close</button>
        </div>
      </form>
    </Dialog>
  );
}
