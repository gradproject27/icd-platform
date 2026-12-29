import { Route, Routes } from "react-router";
import { Home, RequirePermission, RequireSession } from "./auth/RequireSession";
import { SessionProvider } from "./auth/SessionProvider";
import { Layout } from "./components/Layout";
import { AiReportPage } from "./pages/AiReportPage";
import { AssetsPage } from "./pages/AssetsPage";
import { AuditLogPage } from "./pages/AuditLogPage";
import { AuditTrailPage } from "./pages/AuditTrailPage";
import { ConfigurationPage } from "./pages/ConfigurationPage";
import { EntityRiskPage } from "./pages/EntityRiskPage";
import { EntityGraphPage } from "./pages/EntityGraphPage";
import { ExplanationPage } from "./pages/ExplanationPage";
import { IncidentDetailPage } from "./pages/IncidentDetailPage";
import { IncidentListPage } from "./pages/IncidentListPage";
import { LoginPage } from "./pages/LoginPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { OverviewPage } from "./pages/OverviewPage";
import { PasswordPage } from "./pages/PasswordPage";
import { PendingDecisionPage } from "./pages/PendingDecisionPage";
import { ReviewQueuePage } from "./pages/ReviewQueuePage";
import { UploadPage } from "./pages/UploadPage";
import { UsersPage } from "./pages/UsersPage";

// Every page except /login needs a session, and each group of pages the permission its data needs.
// The server decides again on every request; these gates only spare a page full of refusals.
export function App() {
  return (
    <SessionProvider>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route element={<RequireSession />}>
          <Route element={<Layout />}>
            <Route index element={<Home />} />
            <Route element={<RequirePermission permission="incidents.read" what="incidents" />}>
              <Route path="overview" element={<OverviewPage />} />
              <Route path="incidents" element={<IncidentListPage />} />
              <Route path="review" element={<ReviewQueuePage />} />
              <Route path="entities" element={<EntityRiskPage />} />
              <Route path="incidents/:incidentId" element={<IncidentDetailPage />} />
              <Route path="incidents/:incidentId/report" element={<AiReportPage />} />
              <Route path="incidents/:incidentId/decision" element={<PendingDecisionPage />} />
              <Route path="incidents/:incidentId/audit" element={<AuditTrailPage />} />
              <Route path="incidents/:incidentId/explanation" element={<ExplanationPage />} />
              <Route path="incidents/:incidentId/graph" element={<EntityGraphPage />} />
            </Route>
            <Route element={<RequirePermission permission="uploads.create" what="the upload page" />}>
              <Route path="upload" element={<UploadPage />} />
            </Route>
            <Route path="assets" element={<AssetsPage />} />
            <Route path="configuration" element={<ConfigurationPage />} />
            <Route element={<RequirePermission permission="audit.read" what="the audit log" />}>
              <Route path="audit-log" element={<AuditLogPage />} />
            </Route>
            <Route element={<RequirePermission permission="users.manage" what="the accounts" />}>
              <Route path="users" element={<UsersPage />} />
            </Route>
            <Route path="account" element={<PasswordPage />} />
            <Route path="*" element={<NotFoundPage />} />
          </Route>
        </Route>
      </Routes>
    </SessionProvider>
  );
}
