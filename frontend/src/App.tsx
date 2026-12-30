import { Route, Routes } from "react-router";
import { Home, RequirePermission, RequireSession } from "./auth/RequireSession";
import { SessionProvider } from "./auth/SessionProvider";
import { Layout } from "./components/Layout";
import { AccessReviewPage } from "./pages/AccessReviewPage";
import { AdvisorPage } from "./pages/AdvisorPage";
import { AiAnalysisPage } from "./pages/AiAnalysisPage";
import { AiReportPage } from "./pages/AiReportPage";
import { AlertDetailPage } from "./pages/AlertDetailPage";
import { AlertsPage } from "./pages/AlertsPage";
import { AssetsPage } from "./pages/AssetsPage";
import { AttackGraphPage } from "./pages/AttackGraphPage";
import { AuditLogPage } from "./pages/AuditLogPage";
import { AuditTrailPage } from "./pages/AuditTrailPage";
import { CampaignsPage } from "./pages/CampaignsPage";
import { CasesPage } from "./pages/CasesPage";
import { CompliancePage } from "./pages/CompliancePage";
import { ConfigurationPage } from "./pages/ConfigurationPage";
import { ConnectorsPage } from "./pages/ConnectorsPage";
import { CopilotPage } from "./pages/CopilotPage";
import { CoveragePage } from "./pages/CoveragePage";
import { DigestPage } from "./pages/DigestPage";
import { EntityGraphPage } from "./pages/EntityGraphPage";
import { EntityRiskPage } from "./pages/EntityRiskPage";
import { EvaluatePage } from "./pages/EvaluatePage";
import { ExpectedActivityPage } from "./pages/ExpectedActivityPage";
import { ExplanationPage } from "./pages/ExplanationPage";
import { FileIntegrityPage } from "./pages/FileIntegrityPage";
import { GetStartedPage } from "./pages/GetStartedPage";
import { HuntPage } from "./pages/HuntPage";
import { IncidentDetailPage } from "./pages/IncidentDetailPage";
import { IncidentListPage } from "./pages/IncidentListPage";
import { IncidentReportPage } from "./pages/IncidentReportPage";
import { IncidentCopilotPage, IncidentReviewPage, IncidentWorkPage } from "./pages/IncidentWorkPage";
import { InsightsPage } from "./pages/InsightsPage";
import { LoginPage } from "./pages/LoginPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { OperationsPage } from "./pages/OperationsPage";
import { OverviewPage } from "./pages/OverviewPage";
import { PasswordPage } from "./pages/PasswordPage";
import { PendingDecisionPage } from "./pages/PendingDecisionPage";
import { PlaybookPage } from "./pages/PlaybookPage";
import { PlaybooksPage } from "./pages/PlaybooksPage";
import { ResponseCenterPage } from "./pages/ResponseCenterPage";
import { ReviewQueuePage } from "./pages/ReviewQueuePage";
import { RolesPage } from "./pages/RolesPage";
import { RuleDetailPage } from "./pages/RuleDetailPage";
import { RulesPage } from "./pages/RulesPage";
import { ShiftsPage } from "./pages/ShiftsPage";
import { SlaPage } from "./pages/SlaPage";
import { TeamPage } from "./pages/TeamPage";
import { DecoysPage, ThreatIntelPage } from "./pages/ThreatIntelPage";
import { TuningPage } from "./pages/TuningPage";
import { UploadPage } from "./pages/UploadPage";
import { UsersPage } from "./pages/UsersPage";
import { BlindRatingPage } from "./pages/BlindRatingPage";
import { GovernancePage } from "./pages/GovernancePage";
import { ResponseTeamPage } from "./pages/ResponseTeamPage";
import { RiskRegisterPage } from "./pages/RiskRegisterPage";
import { VulnerabilitiesPage } from "./pages/VulnerabilitiesPage";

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
              <Route path="alerts" element={<AlertsPage />} />
              <Route path="alerts/:alertId" element={<AlertDetailPage />} />
              <Route path="insights" element={<InsightsPage />} />
              <Route path="campaigns" element={<CampaignsPage />} />
              <Route path="tuning" element={<TuningPage />} />
              <Route path="shifts" element={<ShiftsPage />} />
              <Route path="threat-intel" element={<ThreatIntelPage />} />
              <Route path="decoys" element={<DecoysPage />} />
              <Route path="graph" element={<AttackGraphPage />} />
              <Route path="copilot" element={<CopilotPage />} />
              <Route path="expected-activity" element={<ExpectedActivityPage />} />
              <Route path="response-team" element={<ResponseTeamPage />} />
              <Route path="sla" element={<SlaPage />} />
              <Route path="digest" element={<DigestPage />} />
              <Route path="incidents" element={<IncidentListPage />} />
              <Route path="cases" element={<CasesPage />} />
              <Route path="ai-analysis" element={<AiAnalysisPage />} />
              <Route path="responses" element={<ResponseCenterPage />} />
              <Route path="review" element={<ReviewQueuePage />} />
              <Route path="entities" element={<EntityRiskPage />} />
              <Route path="incidents/:incidentId" element={<IncidentDetailPage />} />
              <Route path="incidents/:incidentId/report" element={<AiReportPage />} />
              <Route path="incidents/:incidentId/decision" element={<PendingDecisionPage />} />
              <Route path="incidents/:incidentId/audit" element={<AuditTrailPage />} />
              <Route path="incidents/:incidentId/explanation" element={<ExplanationPage />} />
              <Route path="incidents/:incidentId/case-report" element={<IncidentReportPage />} />
              <Route path="incidents/:incidentId/review" element={<IncidentReviewPage />} />
              <Route path="incidents/:incidentId/work" element={<IncidentWorkPage />} />
              <Route path="incidents/:incidentId/copilot" element={<IncidentCopilotPage />} />
              <Route path="incidents/:incidentId/graph" element={<EntityGraphPage />} />
            </Route>
            <Route element={<RequirePermission permission="uploads.create" what="the upload page" />}>
              <Route path="upload" element={<UploadPage />} />
            </Route>
            <Route element={<RequirePermission permission="incidents.read_raw" what="log records" />}>
              <Route path="hunt" element={<HuntPage />} />
              <Route path="file-integrity" element={<FileIntegrityPage />} />
            </Route>
            <Route element={<RequirePermission permission="analysis.run" what="the trial of a rule" />}>
              <Route path="evaluate" element={<EvaluatePage />} />
            </Route>
            <Route element={<RequirePermission permission="compliance.read" what="the compliance pages" />}>
              <Route path="compliance" element={<CompliancePage />} />
              <Route path="access-review" element={<AccessReviewPage />} />
              <Route path="governance" element={<GovernancePage />} />
            </Route>
            <Route element={<RequirePermission permission="soc.manage" what="the workload of the team" />}>
              <Route path="team" element={<TeamPage />} />
            </Route>
            <Route path="operations" element={<OperationsPage />} />
            <Route path="rules" element={<RulesPage />} />
            <Route path="rules/:ruleId" element={<RuleDetailPage />} />
            <Route path="coverage" element={<CoveragePage />} />
            <Route path="advisor" element={<AdvisorPage />} />
            <Route path="playbooks" element={<PlaybooksPage />} />
            <Route path="playbooks/:playbookId" element={<PlaybookPage />} />
            <Route path="get-started" element={<GetStartedPage />} />
            <Route path="connectors" element={<ConnectorsPage />} />
            <Route path="roles" element={<RolesPage />} />
            <Route path="vulnerabilities" element={<VulnerabilitiesPage />} />
            <Route path="risk-register" element={<RiskRegisterPage />} />
              <Route path="blind-rating" element={<BlindRatingPage />} />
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
