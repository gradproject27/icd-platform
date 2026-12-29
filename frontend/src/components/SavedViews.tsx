import { useState } from "react";
import type { SavedView } from "../api/c1";
import { getViews, removeView, saveView } from "../api/console";
import { useCurrentUser, can } from "../auth/useCurrentUser";
import { formText, useAction } from "../hooks/useAction";
import { useLoad } from "../hooks/useLoad";
import { NoticeLine } from "./Page";
import { IconClose } from "./icons";
import { Dialog } from "../shell/Dialog";

/** Named filters of one page. A view is only the filters in the address; it holds no log data. */
export function SavedViews({ page, query, onOpen }: { page: SavedView["page"]; query: string; onOpen: (query: string) => void }) {
  const current = useCurrentUser();
  const me = current.kind === "known" ? current.user : null;
  const { load, setData } = useLoad((signal) => getViews(page, signal), "the saved views", page);
  const { busy, notice, run } = useAction();
  const [naming, setNaming] = useState(false);
  const views = load.kind === "ready" ? load.data.items : [];
  return (
    <div className="views" role="group" aria-label="Saved views">
      <span className="views__label">Saved views</span>
      {views.length === 0 && <span className="muted">None yet</span>}
      {views.map((view) => (
        <span key={view.view_id} className={view.query === query ? "views__item views__item--current" : "views__item"}>
          <button type="button" className="views__open" onClick={() => onOpen(view.query)} title={view.shared ? `Shared by ${view.owner}` : "Only you see it"}>
            {view.name}
            {view.shared && <span className="muted"> · shared</span>}
          </button>
          {(view.owner === me || (view.shared && can(current, "soc.manage"))) && (
            <button type="button" className="views__remove" aria-label={`Remove the view ${view.name}`} disabled={busy} onClick={() => void run(removeView(view.view_id), `View "${view.name}" removed.`, setData)}>
              <IconClose />
            </button>
          )}
        </span>
      ))}
      <button type="button" className="button--quiet" onClick={() => setNaming(true)}>
        Save this view
      </button>
      {!naming && <NoticeLine notice={notice} />}
      {naming && (
        <Dialog title="Save this view" onClose={() => setNaming(false)}>
          <form
            className="stack"
            onSubmit={(event) => {
              event.preventDefault();
              const text = formText(event.currentTarget);
              const name = text("name");
              void run(saveView({ page, name, query, shared: text("shared") === "on" }), `View "${name}" saved.`, (list) => {
                setData(list);
                setNaming(false);
              });
            }}
          >
            <NoticeLine notice={notice} />
            <label className="field">
              Name
              <input name="name" maxLength={80} required autoFocus />
            </label>
            <label className="field--check">
              <input type="checkbox" name="shared" /> Everyone may use it
            </label>
            <button type="submit" disabled={busy}>
              Save
            </button>
          </form>
        </Dialog>
      )}
    </div>
  );
}
