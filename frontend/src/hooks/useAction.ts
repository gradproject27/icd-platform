import { useState } from "react";
import { reasonOf } from "./useLoad";

export type Notice = { bad: boolean; text: string };

/** One write at a time, with what came of it in words. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<Notice | null>(null);
  const run = <T>(action: Promise<T>, done: string | ((answer: T) => string), after?: (answer: T) => void) => {
    setBusy(true);
    setNotice(null);
    return action
      .then(
        (answer) => {
          setNotice({ bad: false, text: typeof done === "function" ? done(answer) : done });
          after?.(answer);
        },
        (cause: unknown) => setNotice({ bad: true, text: `Nothing was changed. ${reasonOf(cause)}` }),
      )
      .finally(() => setBusy(false));
  };
  return { busy, notice, setNotice, run };
}

/** The fields of a submitted form as trimmed text. */
export function formText(form: HTMLFormElement): (name: string) => string {
  const data = new FormData(form);
  return (name) => String(data.get(name) ?? "").trim();
}

/** A moment as a datetime-local field wants it, in the reader's own time zone. */
export const localInput = (date: Date) => new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
