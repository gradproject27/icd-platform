import { useSearchParams } from "react-router";

/** Filters kept in the address, so a refresh or a shared link keeps them. */
export function useUrlFilters() {
  const [params, setParams] = useSearchParams();
  const offset = Math.max(0, Number(params.get("offset")) || 0);
  const replace = (next: URLSearchParams) => setParams(next, { replace: true });
  /** Any change of a filter starts at the first page again. */
  const set = (name: string, value: string | null) => {
    const next = new URLSearchParams(params);
    if (value) next.set(name, value);
    else next.delete(name);
    if (name !== "offset") next.delete("offset");
    replace(next);
  };
  /** The filters as a saved view keeps them: everything but the page of the list. */
  const kept = new URLSearchParams(params);
  kept.delete("offset");
  return {
    params,
    get: (name: string) => params.get(name) ?? "",
    set,
    replace,
    offset,
    query: kept.toString(),
    open: (query: string) => replace(new URLSearchParams(query)),
    clear: () => replace(new URLSearchParams()),
  };
}

/** The value when it is one of the known ones; anything else in the address is ignored. */
export const oneOf = <T extends string>(value: string, known: readonly T[]): T | null =>
  known.find((item) => item === value) ?? null;
