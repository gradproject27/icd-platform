import { can, type CurrentRole } from "./useCurrentUser";

/** Incident readers start at the overview; the platform administrator at the accounts. */
export const homeOf = (current: CurrentRole): string => (can(current, "users.manage") ? "/users" : "/overview");
