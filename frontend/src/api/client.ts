import { ApiError, c1ErrorOf } from "./errors";

// Same origin only (auth-and-threat-model.md A2.14): /api is proxied to the backend by the Vite
// dev server and by nginx, so the browser never makes a cross-origin call.
export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "/api";

export const REQUEST_TIMEOUT_MS = 5_000;

/** Why the whole session, not one request, was refused. */
export type SessionProblem = "signed_out" | "password_change_required";
const listeners = new Set<(problem: SessionProblem) => void>();

/** Calls back when any request is refused because of the session. Returns the unsubscribe. */
export function onSessionProblem(listener: (problem: SessionProblem) => void): () => void {
  listeners.add(listener);
  return () => void listeners.delete(listener);
}

export interface RequestOptions extends RequestInit {
  /** For the few answers that take the server longer than a normal read. */
  timeoutMs?: number;
  /** Called with the response headers of every answer that arrives, before the body is checked. */
  onResponse?: (headers: Headers) => void;
}

/**
 * The only place in the dashboard that calls fetch. Returns the parsed JSON body typed as T,
 * or throws an ApiError. If the caller's own signal aborts, its AbortError is rethrown as is.
 */
export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { onResponse, timeoutMs = REQUEST_TIMEOUT_MS, ...init } = options;
  const controller = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);

  const callerSignal = init.signal;
  const abortFromCaller = () => controller.abort();
  if (callerSignal?.aborted) controller.abort();
  callerSignal?.addEventListener("abort", abortFromCaller);

  const headers = new Headers(init.headers);
  if (!headers.has("Accept")) headers.set("Accept", "application/json");

  let response: Response;
  let text: string;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers,
      credentials: "same-origin",
      signal: controller.signal,
    });
    text = await response.text();
    onResponse?.(response.headers);
  } catch (cause) {
    if (timedOut) {
      throw new ApiError("timeout", `The ICD API did not answer within ${timeoutMs / 1000} seconds.`);
    }
    if (callerSignal?.aborted) throw cause;
    throw new ApiError("network", "Cannot reach the ICD API.");
  } finally {
    clearTimeout(timer);
    callerSignal?.removeEventListener("abort", abortFromCaller);
  }

  if (!response.ok) {
    const body = parseJson(text);
    const c1Error = c1ErrorOf(body);
    if (response.status === 401 && c1Error?.code === "not_authenticated") {
      listeners.forEach((tell) => tell("signed_out"));
    } else if (response.status === 403 && c1Error?.code === "password_change_required") {
      listeners.forEach((tell) => tell("password_change_required"));
    }
    throw new ApiError("http", c1Error?.message ?? `The ICD API answered with HTTP ${response.status}.`, {
      status: response.status,
      body,
      code: c1Error?.code,
    });
  }

  const data = parseJson(text);
  if (data === undefined) {
    throw new ApiError("parse", "The ICD API sent a response that is not valid JSON.");
  }
  return data as T;
}

export function parseJson(text: string): unknown {
  try {
    return JSON.parse(text) as unknown;
  } catch {
    return undefined;
  }
}
