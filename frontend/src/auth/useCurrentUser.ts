import { createContext, useContext, useEffect, useState } from "react";
import type { UserRole } from "../api/contracts";
import { getCurrentUser } from "../api/me";
import type { CurrentUser } from "../api/proposed";
import { rolesWith, type Permission } from "./roles";

/**
 * Who is signed in, from GET /me. "unknown" covers both nobody signed in and a failed read
 * (`failed`): role-restricted views then stay closed. The role only hides or explains; the server
 * checks the permission of every request.
 */
export type CurrentRole =
  | { kind: "loading" }
  | { kind: "known"; user: string; role: UserRole; mustChangePassword?: boolean }
  | { kind: "unknown"; failed?: boolean };

export interface Session {
  current: CurrentRole;
  /** Take over what a login or a password change answered. */
  setUser: (user: CurrentUser | null) => void;
  /** Read GET /me again. */
  refresh: () => void;
}

export const SessionContext = createContext<Session | null>(null);

export const roleOf = (user: CurrentUser | null): CurrentRole =>
  user
    ? { kind: "known", user: user.user, role: user.role, mustChangePassword: user.must_change_password === true }
    : { kind: "unknown" };

export function useSession(): Session {
  const session = useContext(SessionContext);
  if (session === null) throw new Error("useSession needs a SessionProvider.");
  return session;
}

/** The user of the surrounding SessionProvider; without one, read once by the component itself. */
export function useCurrentUser(): CurrentRole {
  const session = useContext(SessionContext);
  const alone = session === null;
  const [current, setCurrent] = useState<CurrentRole>({ kind: "loading" });
  useEffect(() => {
    if (!alone) return;
    const controller = new AbortController();
    getCurrentUser(controller.signal).then(
      (user) => setCurrent(roleOf(user)),
      () => {
        if (!controller.signal.aborted) setCurrent({ kind: "unknown", failed: true });
      },
    );
    return () => controller.abort();
  }, [alone]);
  return session?.current ?? current;
}

export const can = (current: CurrentRole, permission: Permission): boolean =>
  current.kind === "known" && rolesWith(permission).includes(current.role);
