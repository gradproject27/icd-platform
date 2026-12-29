import { useSearchParams } from "react-router";

/** Filters kept in the address, so a refresh or a shared link keeps them. */
export function useUrlFilters() {
  const [params, setParams] = useSearchParams();
  const offset = Math.max(0, Number(params.get("offset")) || 0);
  /** Any change of a filter starts at the first page again. */
  const set = (name: string, value: string | null) => {
    const next = new URLSearchParams(params);
    if (value) next.set(name, value);
    else next.delete(name);
    if (name !== "offset") next.delete("offset");
    setParams(next, { replace: true });
  };
  return { params, get: (name: string) => params.get(name) ?? "", set, offset, clear: () => setParams({}, { replace: true }) };
}

/** The value when it is one of the known ones; anything else in the address is ignored. */
export const oneOf = <T extends string>(value: string, known: readonly T[]): T | null =>
  known.find((item) => item === value) ?? null;
