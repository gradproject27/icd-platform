import { useEffect, useState, type FormEvent } from "react";
import type { UserAccount } from "../api/c1";
import type { UserRole } from "../api/contracts";
import { ApiError } from "../api/errors";
import { changeUser, createUser, listUsers, type UserChange } from "../api/session";
import { ASSIGNABLE_ROLES } from "../auth/roles";
import { useCurrentUser } from "../auth/useCurrentUser";
import { DataTable, type DataTableColumn } from "../components/DataTable";
import { PageHeader } from "../components/Page";
import { PageState } from "../components/PageState";
import { formatLocalDateTime } from "../countdown/clock";
import { ROLE_LABELS, PAGE_LABELS } from "../labels";

type Load = { kind: "loading" } | { kind: "error"; message: string } | { kind: "ready"; items: UserAccount[] };

const reasonOf = (cause: unknown) => (cause instanceof ApiError ? cause.message : "Unexpected error.");

function stateText(user: UserAccount): string {
  if (user.disabled) return "Disabled";
  if (user.locked) return "Locked after wrong passwords";
  return user.must_change_password ? "Waiting for first password change" : "Active";
}

const RoleOptions = () =>
  ASSIGNABLE_ROLES.map((role) => (
    <option key={role} value={role}>
      {ROLE_LABELS[role]}
    </option>
  ));

/** Accounts and roles (Platform Administrator). Every change is audited by the server. */
export function UsersPage() {
  const current = useCurrentUser();
  const [load, setLoad] = useState<Load>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [resetting, setResetting] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    listUsers(controller.signal).then(
      ({ items }) => setLoad({ kind: "ready", items }),
      (cause: unknown) => {
        if (!controller.signal.aborted) setLoad({ kind: "error", message: `Could not load the accounts. ${reasonOf(cause)}` });
      },
    );
    return () => controller.abort();
  }, [attempt]);
  const reload = () => setAttempt((value) => value + 1);

  const change = (username: string, body: UserChange, text: string) =>
    changeUser(username, body).then(
      () => {
        setMessage({ ok: true, text });
        setResetting(null);
        reload();
      },
      (cause: unknown) => {
        setMessage({ ok: false, text: reasonOf(cause) });
        reload();
      },
    );

  const onCreate = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const username = String(data.get("username") ?? "").trim();
    createUser(username, String(data.get("role")) as UserRole, String(data.get("password") ?? "")).then(
      () => {
        form.reset();
        setMessage({ ok: true, text: `Account ${username} created. Its first password must be changed at first sign-in.` });
        reload();
      },
      (cause: unknown) => setMessage({ ok: false, text: reasonOf(cause) }),
    );
  };

  const onReset = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (resetting === null) return;
    const password = String(new FormData(event.currentTarget).get("password") ?? "");
    void change(resetting, { password }, `New first password set for ${resetting}. Its sessions were ended.`);
  };

  const own = current.kind === "known" ? current.user : null;

  return (
    <section>
      <PageHeader title={PAGE_LABELS.users}>Each person has one account and one role. Changing a role or disabling an account ends its sessions.</PageHeader>
      {message && (
        <p className={message.ok ? "note" : "form-error"} role={message.ok ? "status" : "alert"}>
          {message.text}
        </p>
      )}
      {load.kind === "loading" && <PageState kind="loading" message="Loading the accounts…" />}
      {load.kind === "error" && <PageState kind="error" message={load.message} onRetry={reload} />}
      {load.kind === "ready" && (
        <DataTable
          caption="Accounts"
          rows={load.items}
          rowKey={(user) => user.username}
          columns={
            [
              { key: "name", header: "Username", rowHeader: true, renderCell: (user) => <span className="mono">{user.username}</span> },
              {
                key: "role",
                header: "Role",
                renderCell: (user) =>
                  user.username === own ? (
                    `${ROLE_LABELS[user.role]} (you)`
                  ) : (
                    <select
                      aria-label={`Role of ${user.username}`}
                      value={user.role}
                      onChange={(event) => {
                        const role = event.target.value as UserRole;
                        void change(user.username, { role }, `${user.username} is now ${ROLE_LABELS[role]}.`);
                      }}
                    >
                      <RoleOptions />
                    </select>
                  ),
              },
              { key: "state", header: "State", renderCell: stateText },
              { key: "updated", header: "Last change", renderCell: (user) => formatLocalDateTime(user.updated_at) },
              {
                key: "actions",
                header: "Actions",
                renderCell: ({ username, locked, disabled }) => (
                  <span className="row-actions">
                    {locked && (
                      <button type="button" aria-label={`Unlock ${username}`} onClick={() => void change(username, { unlock: true }, `${username} is unlocked.`)}>
                        Unlock
                      </button>
                    )}
                    {username !== own && (
                      <>
                        <button type="button" aria-label={`Set a new password for ${username}`} onClick={() => setResetting(username)}>
                          New password
                        </button>
                        <button
                          type="button"
                          aria-label={`${disabled ? "Enable" : "Disable"} ${username}`}
                          onClick={() => void change(username, { disabled: !disabled }, `${username} is ${disabled ? "enabled" : "disabled"}.`)}
                        >
                          {disabled ? "Enable" : "Disable"}
                        </button>
                      </>
                    )}
                  </span>
                ),
              },
            ] satisfies DataTableColumn<UserAccount>[]
          }
        />
      )}

      {resetting !== null && (
        <form className="box form--narrow" onSubmit={onReset} aria-label={`New password for ${resetting}`}>
          <h2>New password for {resetting}</h2>
          <label className="field">
            First password
            <input key={resetting} name="password" type="password" autoComplete="new-password" required autoFocus />
          </label>
          <span className="row-actions">
            <button type="submit">Set password</button>
            <button type="button" onClick={() => setResetting(null)}>
              Cancel
            </button>
          </span>
        </form>
      )}

      <form className="box form--narrow" onSubmit={onCreate} aria-labelledby="new-account">
        <h2 id="new-account">New account</h2>
        <label className="field">
          Username
          <input name="username" type="text" autoComplete="off" autoCapitalize="none" spellCheck={false} required />
        </label>
        <label className="field">
          Role
          <select name="role" defaultValue="soc_analyst">
            <RoleOptions />
          </select>
        </label>
        <label className="field">
          First password
          <input name="password" type="password" autoComplete="new-password" required />
        </label>
        <button type="submit">Create account</button>
      </form>
    </section>
  );
}
