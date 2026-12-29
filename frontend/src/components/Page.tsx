import type { ReactNode } from "react";
import { Link } from "react-router";
import type { Load } from "../hooks/useLoad";
import type { Notice } from "../hooks/useAction";
import { PageState } from "./PageState";

/** Title, one line on what the page is for, and the page's own controls on the right. */
export function PageHeader({ title, children, actions }: { title: string; children?: ReactNode; actions?: ReactNode }) {
  return (
    <header className="page-header">
      <div>
        <h1>{title}</h1>
        {children && <p className="page-header__intro">{children}</p>}
      </div>
      {actions && <div className="page-header__actions">{actions}</div>}
    </header>
  );
}

export function Card({ title, note, action, children, className = "" }: {
  title: string;
  note?: ReactNode;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`panel card ${className}`.trim()} aria-label={title}>
      <header className="panel__header">
        <div>
          <h2>{title}</h2>
          {note && <p className="card__note">{note}</p>}
        </div>
        {action}
      </header>
      <div className="panel__body">{children}</div>
    </section>
  );
}

export type Tone = "accent" | "ok" | "warn" | "bad" | "high" | "violet" | "cyan" | "quiet";

/** One figure. "—" says that it was not measured, which is not the same as zero. */
export function Stat({ label, value, note, tone, to, large }: {
  label: string;
  value: string | number | null;
  note?: ReactNode;
  tone?: Tone;
  to?: string;
  large?: boolean;
}) {
  const body = (
    <>
      <span className="kpi__label">{label}</span> <span className="kpi__value">{value ?? "—"}</span>{" "}
      {note && <span className="kpi__note">{note}</span>}
    </>
  );
  const className = `kpi${tone && value !== null && value !== 0 ? ` kpi--${tone}` : ""}${large ? " kpi--large" : ""}`;
  return to ? <Link className={className} to={to}>{body}</Link> : <div className={className}>{body}</div>;
}

export const StatRow = ({ children }: { children: ReactNode }) => <div className="kpi-row">{children}</div>;

/** A row of filter buttons of which one is chosen. */
export function Chips<T extends string>({ label, value, options, onChange }: {
  label: string;
  value: T | "";
  options: readonly (readonly [value: T | "", label: string, count?: number])[];
  onChange: (value: T | "") => void;
}) {
  return (
    <div className="chips" role="group" aria-label={label}>
      {options.map(([key, text, count]) => (
        <button key={key} type="button" className="chips__item" aria-pressed={key === value} onClick={() => onChange(key)}>
          {text}
          {count !== undefined && <span className="chips__count"> {count}</span>}
        </button>
      ))}
    </div>
  );
}

/** What a list or a figure shows when it is not there: loading, the reason, or the data. */
export function Loaded<T>({ load, reload, what, children }: {
  load: Load<T>;
  reload: () => void;
  what: string;
  children: (data: T) => ReactNode;
}) {
  if (load.kind === "loading") return <PageState kind="loading" message={`Loading ${what}…`} />;
  if (load.kind === "error") return <PageState kind="error" message={load.message} onRetry={load.notFound ? undefined : reload} />;
  return <>{children(load.data)}</>;
}

export function Empty({ title, children, icon }: { title: string; children?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="empty" role="status">
      {icon && <span className="empty__icon">{icon}</span>}
      <p className="empty__title">{title}</p>
      {children && <div className="empty__text">{children}</div>}
    </div>
  );
}

export function NoticeLine({ notice }: { notice: Notice | null }) {
  if (!notice) return null;
  return (
    <p className={notice.bad ? "form-error" : "form-ok"} role={notice.bad ? "alert" : "status"}>
      {notice.text}
    </p>
  );
}

/** A share as a bar with its numbers in words; the bar is decoration. */
export function Meter({ label, note, part, whole, tone = "accent" }: { label: string; note?: string; part: number; whole: number; tone?: Tone }) {
  const share = whole > 0 ? part / whole : null;
  return (
    <div className={`meter meter--${tone}`}>
      <p className="meter__head">
        <span>{label}</span>
        <strong>{share === null ? "—" : `${part} of ${whole} · ${Math.round(share * 100)}%`}</strong>
      </p>
      {note && <p className="card__note">{note}</p>}
      <div className="meter__track" aria-hidden="true">
        <span style={{ inlineSize: `${(share ?? 0) * 100}%` }} />
      </div>
    </div>
  );
}

export function Badge({ tone = "quiet", children }: { tone?: Tone; children: ReactNode }) {
  return <span className={`badge badge--${tone}`}>{children}</span>;
}

export function Switch({ label, on, disabled, onChange }: { label: string; on: boolean; disabled?: boolean; onChange: (on: boolean) => void }) {
  return (
    <button type="button" role="switch" className="switch" aria-checked={on} aria-label={label} disabled={disabled} onClick={() => onChange(!on)}>
      <span aria-hidden="true" />
    </button>
  );
}
