import { Navigate, Outlet, useLocation } from "react-router";
import { PageState } from "../components/PageState";
import { RoleGate } from "../components/RoleGate";
import { PasswordPage } from "../pages/PasswordPage";
import { homeOf } from "./home";
import { rolesWith, type Permission } from "./roles";
import { useCurrentUser, useSession } from "./useCurrentUser";

/** Everything inside needs a signed-in user whose own password is set. */
export function RequireSession() {
  const { current, refresh } = useSession();
  const location = useLocation();
  if (current.kind === "loading") return <PageState kind="loading" message="Checking your session…" />;
  if (current.kind === "unknown") {
    if (current.failed) {
      return (
        <PageState
          kind="error"
          message="Could not check who is signed in: the ICD API did not answer as expected."
          onRetry={refresh}
        />
      );
    }
    return <Navigate to="/login" replace state={{ from: `${location.pathname}${location.search}${location.hash}` }} />;
  }
  if (current.mustChangePassword) return <PasswordPage />;
  return <Outlet />;
}

/** The pages inside are for the roles with this permission; others read why. */
export function RequirePermission({ permission, what }: { permission: Permission; what: string }) {
  const current = useCurrentUser();
  return (
    <RoleGate current={current} allowed={rolesWith(permission)} what={what}>
      <Outlet />
    </RoleGate>
  );
}

/** "/": the first page this role can use. */
export function Home() {
  return <Navigate to={homeOf(useCurrentUser())} replace />;
}
