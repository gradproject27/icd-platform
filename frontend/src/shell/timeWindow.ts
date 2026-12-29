import { createContext, useCallback, useContext, useState } from "react";

// One time range for the whole console. "All time" is the default on purpose: ICD also reads logs
// that are weeks old when they are uploaded, and those must not look like an empty queue.

export const TIME_WINDOWS = {
  all: { label: "All time", hours: null },
  "24h": { label: "Last 24 hours", hours: 24 },
  "7d": { label: "Last 7 days", hours: 24 * 7 },
  "30d": { label: "Last 30 days", hours: 24 * 30 },
} as const;
export type TimeWindow = keyof typeof TIME_WINDOWS;
export const TIME_WINDOW_KEY = "icd-time-window";

const isWindow = (value: string | null): value is TimeWindow => value !== null && Object.hasOwn(TIME_WINDOWS, value);

function readWindow(): TimeWindow {
  try {
    const value = window.localStorage.getItem(TIME_WINDOW_KEY);
    return isWindow(value) ? value : "all";
  } catch {
    return "all";
  }
}

type TimeWindowState = { value: TimeWindow; hours: number | null; label: string; set: (value: TimeWindow) => void };
export const TimeWindowContext = createContext<TimeWindowState>({
  value: "all",
  hours: null,
  label: TIME_WINDOWS.all.label,
  set: () => undefined,
});
export const useTimeWindow = () => useContext(TimeWindowContext);

/** The state behind the context; the Layout owns it. */
export function useTimeWindowState(): TimeWindowState {
  const [value, setValue] = useState<TimeWindow>(readWindow);
  const set = useCallback((next: TimeWindow) => {
    setValue(next);
    try {
      window.localStorage.setItem(TIME_WINDOW_KEY, next);
    } catch {
      // Blocked storage: the choice lasts for this page only.
    }
  }, []);
  return { value, set, ...TIME_WINDOWS[value] };
}
