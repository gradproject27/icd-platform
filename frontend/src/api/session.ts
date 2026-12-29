import type { UserRole } from "./contracts";
import type { UserAccount, UserList } from "./c1";
import { request } from "./client";
import type { CurrentUser } from "./proposed";

const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

/** POST /auth/login. The session is an HttpOnly cookie; the page never sees it. */
export const login = (username: string, password: string) =>
  request<CurrentUser>("/auth/login", json("POST", { username, password }));

export const logout = () => request<unknown>("/auth/logout", { method: "POST" });

export const changePassword = (current: string, next: string) =>
  request<CurrentUser>("/auth/password", json("POST", { current_password: current, new_password: next }));

export const listUsers = (signal?: AbortSignal) => request<UserList>("/users", { signal });

export const createUser = (username: string, role: UserRole, password: string) =>
  request<UserAccount>("/users", json("POST", { username, role, password }));

export interface UserChange {
  role?: UserRole;
  disabled?: boolean;
  unlock?: boolean;
  password?: string;
}

export const changeUser = (username: string, change: UserChange) =>
  request<UserAccount>(`/users/${encodeURIComponent(username)}`, json("PATCH", change));
