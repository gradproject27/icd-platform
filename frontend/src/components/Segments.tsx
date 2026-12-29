import { Link } from "react-router";

/** Two or more pages that show the same thing in another way. */
export function Segments({ label, items, current }: { label: string; items: readonly (readonly [to: string, label: string])[]; current: string }) {
  return (
    <nav className="segments" aria-label={label}>
      {items.map(([to, text]) => (
        <Link key={to} to={to} aria-current={to === current ? "page" : undefined}>
          {text}
        </Link>
      ))}
    </nav>
  );
}
