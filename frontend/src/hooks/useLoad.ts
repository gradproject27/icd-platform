import { useEffect, useState } from "react";
import { ApiError } from "../api/errors";

export type Load<T> =
  | { kind: "loading" }
  | { kind: "error"; message: string; notFound: boolean }
  | { kind: "ready"; data: T };

export const reasonOf = (cause: unknown) => (cause instanceof ApiError ? cause.message : "Unexpected error.");

/**
 * One GET with loading, error and retry. It reads again when `key` changes and keeps showing the
 * old answer until the new one is there. `what` completes "Could not load …".
 */
export function useLoad<T>(read: (signal: AbortSignal) => Promise<T>, what: string, key = "") {
  const [load, setLoad] = useState<Load<T>>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    read(controller.signal).then(
      (data) => setLoad({ kind: "ready", data }),
      (cause: unknown) => {
        if (controller.signal.aborted) return;
        const notFound = cause instanceof ApiError && cause.status === 404;
        setLoad({ kind: "error", message: `Could not load ${what}. ${reasonOf(cause)}`, notFound });
      },
    );
    return () => controller.abort();
    // `read` is a new function on every render; the key says when the question is another one.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, attempt]);
  return { load, reload: () => setAttempt((value) => value + 1), setData: (data: T) => setLoad({ kind: "ready", data }) };
}
