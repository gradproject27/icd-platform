import { useState, type FormEvent } from "react";
import { ApiError } from "../api/errors";
import { changePassword } from "../api/session";
import { useSession } from "../auth/useCurrentUser";

/** Change your own password; also the only page an account with a first password can use. */
export function PasswordPage() {
  const { current, setUser } = useSession();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const first = current.kind === "known" && current.mustChangePassword;

  const onSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const next = String(data.get("next") ?? "");
    setDone(false);
    if (next !== data.get("repeat")) {
      setError("The two new passwords are not the same.");
      return;
    }
    setBusy(true);
    setError(null);
    changePassword(String(data.get("current") ?? ""), next).then(
      (user) => {
        setBusy(false);
        setDone(true);
        form.reset();
        setUser(user);
      },
      (cause: unknown) => {
        setBusy(false);
        setError(cause instanceof ApiError ? cause.message : "Unexpected error.");
      },
    );
  };

  return (
    <section className={first ? "login" : undefined}>
      <h1>{first ? "Choose your own password" : "Change your password"}</h1>
      <p>
        {first && "An administrator set your first password, so it has to be replaced before you can go on. "}
        Use a long phrase that you use nowhere else. Your other sessions are signed out.
      </p>
      <form className="login__form form--narrow" onSubmit={onSubmit}>
        <label>
          Current password
          <input name="current" type="password" autoComplete="current-password" required />
        </label>
        <label>
          New password
          <input name="next" type="password" autoComplete="new-password" required />
        </label>
        <label>
          New password again
          <input name="repeat" type="password" autoComplete="new-password" required />
        </label>
        <button type="submit" disabled={busy}>
          {busy ? "Saving…" : "Change password"}
        </button>
      </form>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      {done && <p role="status">Your password was changed.</p>}
    </section>
  );
}
