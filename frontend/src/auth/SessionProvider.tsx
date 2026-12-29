import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { onSessionProblem } from "../api/client";
import { getCurrentUser } from "../api/me";
import type { CurrentUser } from "../api/proposed";
import { roleOf, SessionContext, type CurrentRole } from "./useCurrentUser";

/**
 * One session for the whole dashboard. When any request is answered "not signed in" or "change
 * your password first", everyone who shows the session learns it at once.
 */
export function SessionProvider({ children }: { children: ReactNode }) {
  const [current, setCurrent] = useState<CurrentRole>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    getCurrentUser(controller.signal).then(
      (user) => setCurrent(roleOf(user)),
      () => {
        if (!controller.signal.aborted) setCurrent({ kind: "unknown", failed: true });
      },
    );
    return () => controller.abort();
  }, [attempt]);

  useEffect(
    () =>
      onSessionProblem((problem) => {
        if (problem === "signed_out") setCurrent({ kind: "unknown" });
        else setCurrent((now) => (now.kind === "known" ? { ...now, mustChangePassword: true } : now));
      }),
    [],
  );

  const setUser = useCallback((user: CurrentUser | null) => setCurrent(roleOf(user)), []);
  const refresh = useCallback(() => {
    setCurrent({ kind: "loading" });
    setAttempt((value) => value + 1);
  }, []);
  const session = useMemo(() => ({ current, setUser, refresh }), [current, setUser, refresh]);
  return <SessionContext value={session}>{children}</SessionContext>;
}
