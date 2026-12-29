import { useCallback, useEffect, useSyncExternalStore } from "react";

export type Theme = "dark" | "light";

/** localStorage key for the user's theme choice (a per-browser convenience, never required). */
export const THEME_STORAGE_KEY = "icd-theme";

/** The console opens dark, whatever the OS says; the user can choose light. */
export const DEFAULT_THEME: Theme = "dark";

/** The saved choice, or the default when the user never picked one or storage is blocked. */
export function readTheme(): Theme {
  try {
    const value = window.localStorage.getItem(THEME_STORAGE_KEY);
    return value === "dark" || value === "light" ? value : DEFAULT_THEME;
  } catch {
    return DEFAULT_THEME;
  }
}

function storeTheme(theme: Theme) {
  try {
    window.localStorage.setItem(THEME_STORAGE_KEY, theme);
  } catch {
    // Private mode or blocked storage: the choice lasts for this page only.
  }
}

const listeners = new Set<() => void>();
const subscribe = (listener: () => void) => {
  listeners.add(listener);
  return () => void listeners.delete(listener);
};
const shown = (): Theme => {
  const value = document.documentElement.dataset.theme;
  return value === "dark" || value === "light" ? value : readTheme();
};

/** Sets <html data-theme>. main.tsx calls it before the first render, so nothing flashes. */
export function applyTheme(theme: Theme) {
  document.documentElement.dataset.theme = theme;
  listeners.forEach((listener) => listener());
}

/** The theme in use, the same for every caller, and a toggle that saves the other one. */
export function useTheme() {
  const theme = useSyncExternalStore(subscribe, shown);
  useEffect(() => {
    if (document.documentElement.dataset.theme !== theme) applyTheme(theme);
  }, [theme]);
  const toggle = useCallback(() => {
    const next: Theme = shown() === "dark" ? "light" : "dark";
    storeTheme(next);
    applyTheme(next);
  }, []);
  return { theme, toggle };
}
