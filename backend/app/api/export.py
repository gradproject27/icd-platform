"""Write the JSON Schemas of the API shapes to docs/api/schemas/ at the repo root.

Run from backend/: python -m app.api.export
"""

from pathlib import Path

from pydantic import BaseModel

from app.api.alerts import AlertDetail, AlertList, RuleCatalogue
from app.api.audit import AuditPage, AuditVerification, ExportCheck
from app.api.cases import (
    AssignRequest,
    CaseFile,
    CaseOwners,
    NoteRequest,
    RelatedIncidents,
    ReopenRequest,
    ReportExport,
    VerdictRequest,
)
from app.api.incidents import ConfidenceEvidence
from app.api.responses import ResponseActionList, ResponsePreview, ResponseRules
from app.api.schemas import (
    AuditTrail,
    ContainmentList,
    CurrentUser,
    DatasetList,
    DecisionRecord,
    DecisionRequest,
    EntityRiskList,
    ErrorResponse,
    EventPage,
    IncidentCounts,
    IncidentEventList,
    IncidentKeyFacts,
    IncidentList,
    IncidentSummary,
    Job,
    JobAccepted,
    NotificationList,
    OriginalRecord,
    QuarantinePage,
    RecentDecisionList,
    ResponseWindow,
    ScenarioCatalogue,
    Upload,
    UploadAccepted,
)
from app.assets.schemas import (
    AssetHistory,
    AssetPage,
    AssetProfiles,
    BusinessOverview,
    ImportResult,
)
from app.auth.schemas import UserList
from app.contracts.export import schema_text
from app.grc import controls, documents, planning
from app.soc import (
    aftermath,
    breach,
    connectors,
    copilot,
    detections,
    files,
    graph,
    intel,
    metrics,
    posture,
    ratings,
    risks,
    search,
    vulnerabilities,
    work,
)

SHAPES: dict[str, type[BaseModel]] = {
    "dataset-list": DatasetList,
    "upload-accepted": UploadAccepted,
    "upload": Upload,
    "job-accepted": JobAccepted,
    "job": Job,
    "event-page": EventPage,
    "quarantine-page": QuarantinePage,
    "error-response": ErrorResponse,
    "incident-list": IncidentList,
    "incident-summary": IncidentSummary,
    "incident-event-list": IncidentEventList,
    "incident-key-facts": IncidentKeyFacts,
    "original-record": OriginalRecord,
    "audit-trail": AuditTrail,
    "response-window": ResponseWindow,
    "containment-list": ContainmentList,
    "decision-request": DecisionRequest,
    "decision-record": DecisionRecord,
    "notification-list": NotificationList,
    "current-user": CurrentUser,
    "scenario-catalogue": ScenarioCatalogue,
    "recent-decision-list": RecentDecisionList,
    "entity-risk-list": EntityRiskList,
    "incident-counts": IncidentCounts,
    "confidence-evidence": ConfidenceEvidence,
    "asset-page": AssetPage,
    "asset-history": AssetHistory,
    "asset-import-result": ImportResult,
    "asset-profiles": AssetProfiles,
    "business-overview": BusinessOverview,
    "audit-page": AuditPage,
    "audit-verification": AuditVerification,
    "user-list": UserList,
    "alert-list": AlertList,
    "alert-detail": AlertDetail,
    "rule-catalogue": RuleCatalogue,
    "case-file": CaseFile,
    "case-owners": CaseOwners,
    "case-assign-request": AssignRequest,
    "case-note-request": NoteRequest,
    "case-verdict-request": VerdictRequest,
    "incident-reopen-request": ReopenRequest,
    "related-incidents": RelatedIncidents,
    "report-export": ReportExport,
    "export-check": ExportCheck,
    "response-action-list": ResponseActionList,
    "response-preview": ResponsePreview,
    "response-rules": ResponseRules,
    # The console (app/soc)
    "connector-list": connectors.ConnectorList,
    "connector-created": connectors.ConnectorCreated,
    "connector-input": connectors.ConnectorInput,
    "copilot-thread": copilot.CopilotThread,
    "rule-states": detections.RuleStates,
    "expected-activity-list": detections.ExpectedActivityList,
    "expected-activity-input": detections.ExpectedActivityInput,
    "rule-quality-list": detections.RuleQualityList,
    "detection-coverage": detections.Coverage,
    "rule-trial": detections.RuleTrial,
    "trial-result": detections.TrialResult,
    "file-change-page": files.FileChangePage,
    "attack-graph": graph.AttackGraph,
    "campaign-list": graph.CampaignList,
    "indicator-page": intel.IndicatorPage,
    "indicator-input": intel.IndicatorInput,
    "indicator-import": intel.IndicatorImport,
    "incident-knowledge": intel.IncidentKnowledge,
    "operations-figures": metrics.OperationsFigures,
    "insight-figures": metrics.InsightFigures,
    "sla-report": metrics.SlaReport,
    "sla-targets": metrics.SlaTargets,
    "team-figures": metrics.TeamFigures,
    "digest": metrics.Digest,
    "setup": posture.Setup,
    "advice-list": posture.AdviceList,
    "compliance": posture.Compliance,
    "access-review": posture.AccessReview,
    "access-review-input": posture.AccessReviewInput,
    "event-search": search.EventSearch,
    "event-facets": search.EventFacets,
    "search-results": search.SearchResults,
    "risk-register": risks.RiskRegister,  # also holds RiskAfterResponse
    "risk-input": risks.RiskInput,
    "risk-treatment-input": risks.TreatmentInput,
    "risk-acceptance-decision": risks.AcceptanceDecision,
    "risk-closure": risks.RiskClosure,
    "breach-file": breach.BreachFile,
    "breach-input": breach.BreachInput,
    "breach-withdrawal": breach.BreachWithdrawal,
    "csirt-roles": breach.CsirtRoles,
    "governance": controls.Governance,
    "clause-link-input": controls.ClauseLinkInput,
    "mappings": controls.Mappings,
    "mapping-input": controls.MappingInput,
    "mapping-decision": controls.MappingDecision,
    "regulation-list": documents.RegulationList,
    "regulation-text": documents.RegulationText,
    "clause-review": documents.ClauseReview,
    "policy-list": documents.PolicyList,
    "policy-draft": documents.PolicyDraft,
    "policy-change": documents.PolicyChange,
    "version-approval": documents.VersionApproval,
    "ai-models": documents.AiModels,
    "ai-model-input": documents.AiModelInput,
    "ai-model-approval": documents.AiModelApproval,
    "budget-plan": planning.BudgetPlan,
    "option-input": planning.OptionInput,
    "recovery-sites": planning.RecoverySites,
    "contract-input": planning.ContractInput,
    "contract-check": planning.ContractCheck,
    "rating-rounds": ratings.RoundList,
    "rating-round-input": ratings.RoundInput,
    "rating-round-end": ratings.RoundEnd,
    "rating-sheet": ratings.RatingSheet,
    "rating-input": ratings.RatingInput,
    "rating-results": ratings.RatingResults,
    "csirt-input": breach.CsirtInput,
    "incident-review": aftermath.IncidentReview,
    "review-input": aftermath.ReviewInput,
    "response-time-report": aftermath.ResponseTimeReport,
    "grc-record": aftermath.GrcRecord,
    "vulnerability-page": vulnerabilities.VulnerabilityPage,
    "vulnerability-input": vulnerabilities.VulnerabilityInput,
    "vulnerability-change": vulnerabilities.VulnerabilityChange,
    "vulnerability-verification": vulnerabilities.Verification,
    "vulnerability-import": vulnerabilities.VulnerabilityImport,
    "case-work": work.CaseWork,
    "playbook-list": work.PlaybookList,
    "playbook-input": work.PlaybookInput,
    "handover-list": work.HandoverList,
    "saved-view-list": work.SavedViewList,
}

# The repo root's docs/api/schemas/ folder: works from a repo checkout only.
SCHEMA_DIR = Path(__file__).resolve().parents[3] / "docs" / "api" / "schemas"


def main() -> None:
    SCHEMA_DIR.mkdir(parents=True, exist_ok=True)
    for name, model in SHAPES.items():
        path = SCHEMA_DIR / f"{name}.schema.json"
        with path.open("w", encoding="utf-8", newline="\n") as f:
            f.write(schema_text(model))
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
