import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import type { CurrentRole } from "../auth/useCurrentUser";
import { ROLE_LABELS } from "../labels";

const roleText = (current: CurrentRole) =>
  current.kind === "known" ? ROLE_LABELS[current.role] : current.kind === "loading" ? "Checking role…" : "Role unknown";

/** Who is signed in, with the password page and the sign-out behind one button. */
export function UserMenu({ current, onSignOut }: { current: CurrentRole; onSignOut: (() => void) | null }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const name = current.kind === "known" ? current.user : "";

  useEffect(() => {
    if (!open) return;
    const onDown = (event: PointerEvent) => {
      if (!box.current?.contains(event.target as Node)) setOpen(false);
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setOpen(false);
      button.current?.focus();
    };
    document.addEventListener("pointerdown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const face = (
    <>
      <span className="user-menu__avatar" aria-hidden="true">
        {name.slice(0, 2).toUpperCase() || "?"}
      </span>
      <span className="user-menu__text">
        {name && <span className="user-menu__name">{name}</span>}
        <span className="user-menu__role">{roleText(current)}</span>
      </span>
    </>
  );
  if (onSignOut === null || current.kind !== "known") return <div className="user-menu user-menu__face">{face}</div>;

  return (
    <div className="user-menu" ref={box}>
      <button
        ref={button}
        type="button"
        className="user-menu__face"
        aria-expanded={open}
        aria-controls="user-menu"
        title="Your account"
        onClick={() => setOpen((value) => !value)}
      >
        {face}
      </button>
      {open && (
        <div id="user-menu" className="popover user-menu__panel">
          <Link to="/account" onClick={() => setOpen(false)}>
            Password
          </Link>
          <button type="button" onClick={onSignOut}>
            Sign out
          </button>
        </div>
      )}
    </div>
  );
}
