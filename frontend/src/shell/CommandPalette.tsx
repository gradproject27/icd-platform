import { useEffect, useId, useMemo, useState, type ReactNode } from "react";
import { useNavigate } from "react-router";
import type { SearchHit } from "../api/c1";
import { searchAll } from "../api/console";
import { can, type CurrentRole } from "../auth/useCurrentUser";
import { IconIncidents, IconSearch } from "../components/icons";
import { Dialog } from "./Dialog";
import { NAV_ITEMS } from "./navigation";

const KIND: Record<SearchHit["kind"], { label: string; path: (id: string) => string }> = {
  incident: { label: "Incident", path: (id) => `/incidents/${encodeURIComponent(id)}` },
  alert: { label: "Alert", path: (id) => `/alerts/${encodeURIComponent(id)}` },
  asset: { label: "Asset", path: (id) => `/assets?q=${encodeURIComponent(id)}` },
  rule: { label: "Rule", path: (id) => `/rules/${encodeURIComponent(id)}` },
  indicator: { label: "Indicator", path: (id) => `/threat-intel?q=${encodeURIComponent(id)}` },
  playbook: { label: "Playbook", path: (id) => `/playbooks/${encodeURIComponent(id)}` },
};
const SEARCH_DELAY_MS = 180;
const INCIDENT_ID = /^inc-\S+$/;

type Entry = { key: string; group: string; label: string; detail: string; icon?: ReactNode; run: () => void };

export type PaletteAction = { label: string; detail: string; run: () => void };

/** Ctrl K: go to any page, run a command, or find an incident, alert, asset, rule or indicator. */
export function CommandPalette({ current, actions, onClose }: { current: CurrentRole; actions: PaletteAction[]; onClose: () => void }) {
  const navigate = useNavigate();
  const listId = useId();
  const [text, setText] = useState("");
  const [picked, setPicked] = useState(0);
  const [found, setFound] = useState<{ q: string; items: SearchHit[]; failed: boolean }>({ q: "", items: [], failed: false });
  const q = text.trim();
  const searches = q.length >= 2 && can(current, "incidents.read");

  useEffect(() => {
    if (!searches) return;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      searchAll(q, controller.signal).then(
        (answer) => setFound({ q, items: answer.items, failed: false }),
        () => !controller.signal.aborted && setFound({ q, items: [], failed: true }),
      );
    }, SEARCH_DELAY_MS);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [q, searches]);

  const entries = useMemo<Entry[]>(() => {
    const words = q.toLowerCase().split(/\s+/).filter(Boolean);
    const fits = (...parts: string[]) => words.every((word) => parts.join(" ").toLowerCase().includes(word));
    const go = (to: string) => () => navigate(to);
    const direct: Entry[] = INCIDENT_ID.test(q) && can(current, "incidents.read")
      ? [{ key: "direct", group: "Go to", label: `Open incident ${q}`, detail: "By its ID", icon: <IconIncidents />, run: go(`/incidents/${encodeURIComponent(q)}`) }]
      : [];
    const hits: Entry[] = searches && found.q === q
      ? found.items.map((hit) => ({ key: `${hit.kind}-${hit.id}`, group: "Found", label: hit.title, detail: `${KIND[hit.kind].label} · ${hit.detail}`, run: go(KIND[hit.kind].path(hit.id)) }))
      : [];
    const pages: Entry[] = NAV_ITEMS.filter((item) => can(current, item.needs) && fits(item.label, item.hint)).map((item) => ({
      key: item.to, group: "Pages", label: item.label, detail: item.hint, icon: item.icon, run: go(item.to),
    }));
    const commands: Entry[] = actions.filter((action) => fits(action.label, action.detail)).map((action) => ({
      key: action.label, group: "Commands", label: action.label, detail: action.detail, run: action.run,
    }));
    return [...direct, ...hits, ...pages, ...commands];
  }, [q, searches, found, current, actions, navigate]);

  const index = Math.min(picked, Math.max(0, entries.length - 1));
  const choose = (entry: Entry | undefined) => {
    if (!entry) return;
    onClose();
    entry.run();
  };
  const waiting = searches && found.q !== q;

  return (
    <Dialog title="Search and commands" hideTitle className="palette" onClose={onClose}>
      <div className="palette__field">
        <IconSearch />
        <input
          autoFocus
          role="combobox"
          aria-label="Search incidents, alerts, assets and pages, or run a command"
          aria-expanded="true"
          aria-controls={listId}
          aria-activedescendant={entries[index] ? `${listId}-${index}` : undefined}
          placeholder="Search incidents, alerts, assets, or run a command…"
          autoComplete="off"
          spellCheck={false}
          value={text}
          onChange={(event) => {
            setText(event.target.value);
            setPicked(0);
          }}
          onKeyDown={(event) => {
            const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
            if (step !== undefined && entries.length > 0) {
              event.preventDefault();
              setPicked((index + step + entries.length) % entries.length);
            } else if (event.key === "Enter") {
              event.preventDefault();
              choose(entries[index]);
            }
          }}
        />
        <kbd>Esc</kbd>
      </div>
      <ul id={listId} role="listbox" aria-label="Results" className="palette__list">
        {entries.map((entry, at) => (
          <li key={entry.key} role="presentation">
            {entry.group !== entries[at - 1]?.group && <p className="palette__group">{entry.group}</p>}
            <div
              id={`${listId}-${at}`}
              role="option"
              aria-selected={at === index}
              ref={at === index ? (node) => node?.scrollIntoView?.({ block: "nearest" }) : undefined}
              onPointerMove={() => setPicked(at)}
              onClick={() => choose(entry)}
            >
              {entry.icon}
              <span className="palette__label">{entry.label}</span>
              <span className="palette__detail">{entry.detail}</span>
            </div>
          </li>
        ))}
      </ul>
      <p className="palette__status" role="status">
        {waiting ? "Searching…" : found.failed && found.q === q && searches ? "The search is unavailable. Pages and commands still work." : entries.length === 0 ? "Nothing found." : "↑ ↓ to choose, Enter to open"}
      </p>
    </Dialog>
  );
}
