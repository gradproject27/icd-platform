import { useState, type FormEvent } from "react";
import { Navigate, useLocation } from "react-router";
import { ApiError } from "../api/errors";
import { login } from "../api/session";
import { homeOf } from "../auth/home";
import { useSession } from "../auth/useCurrentUser";

/** Where the user was going before the login, if it is a page of this dashboard. */
function targetOf(state: unknown): string | null {
  const from = (state as { from?: unknown } | null)?.from;
  return typeof from === "string" && from.startsWith("/") && !from.startsWith("//") && from !== "/" ? from : null;
}

/** Standalone sign-in page (no layout). The session is a cookie that scripts cannot read. */
export function LoginPage() {
  const { current, setUser } = useSession();
  const location = useLocation();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (current.kind === "known") return <Navigate to={targetOf(location.state) ?? homeOf(current)} replace />;

  const onSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    setBusy(true);
    setError(null);
    login(String(data.get("username") ?? ""), String(data.get("password") ?? "")).then(setUser, (cause: unknown) => {
      setBusy(false);
      setError(cause instanceof ApiError ? cause.message : "Unexpected error.");
      const field = form.elements.namedItem("password");
      if (field instanceof HTMLInputElement) {
        field.value = "";
        field.focus();
      }
    });
  };

  return (
    <main className="login">
      <h1>Sign in to ICD</h1>
      <form className="login__form" onSubmit={onSubmit}>
        <label>
          Username
          <input name="username" type="text" autoComplete="username" autoCapitalize="none" spellCheck={false} required autoFocus />
        </label>
        <label>
          Password
          <input name="password" type="password" autoComplete="current-password" required />
        </label>
        <button type="submit" disabled={busy}>
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </form>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      <p className="muted">Forgotten your password? A Platform Administrator can set a new one.</p>
    </main>
  );
}
