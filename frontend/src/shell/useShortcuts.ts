import { useEffect, useRef } from "react";

const GO_MS = 1200;
const isTyping = (target: EventTarget | null) =>
  target instanceof HTMLElement && (target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName));

/**
 * Keyboard shortcuts of the console: Ctrl or Cmd with K or J, "?" and "g" followed by a page's key.
 * Single keys do nothing while somebody types or a dialog is open.
 */
export function useShortcuts(handlers: { palette: () => void; copilot: () => void; help: () => void; go: (key: string) => void }) {
  const latest = useRef(handlers);
  useEffect(() => {
    latest.current = handlers;
  });
  useEffect(() => {
    let goUntil = 0;
    const onKey = (event: KeyboardEvent) => {
      const key = event.key.toLowerCase();
      if ((event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey && (key === "k" || key === "j")) {
        event.preventDefault();
        if (key === "k") latest.current.palette();
        else latest.current.copilot();
        return;
      }
      if (event.ctrlKey || event.metaKey || event.altKey || isTyping(event.target)) return;
      if (document.querySelector("dialog[open]")) return;
      if (event.key === "?") latest.current.help();
      else if (event.timeStamp < goUntil) {
        goUntil = 0;
        latest.current.go(key);
      } else if (key === "g") goUntil = event.timeStamp + GO_MS;
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);
}
