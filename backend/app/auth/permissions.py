"""Who may do what: the one role-permission matrix (P0-03). Anything not listed is refused.

ROUTES names the permission of every route. A route that is missing here cannot be called at all,
and tests/auth/test_permissions.py fails, so a new route never opens by accident.
"""

from enum import StrEnum

from app.contracts import UserRole

ANALYST = UserRole.SOC_ANALYST  # Security Analyst
MANAGER = UserRole.SOC_MANAGER  # Security Manager
OWNER = UserRole.RISK_OWNER
AUDITOR = UserRole.AUDITOR
ADMIN = UserRole.SYSTEM_ADMINISTRATOR  # Platform Administrator


class Permission(StrEnum):
    PUBLIC = "public"  # no session: the health check and the login
    SIGNED_IN = "signed_in"  # any account
    READ_INCIDENTS = "incidents.read"
    READ_RAW = "incidents.read_raw"  # original log lines, not masked
    DECIDE = "incidents.decide"
    CLOSE = "incidents.close"
    WORK_CASES = "cases.work"  # owner, notes, verdict
    EXPORT_REPORT = "incidents.export"  # the whole incident with real names and its audit records
    RUN_ANALYSIS = "analysis.run"
    READ_INCIDENT_AUDIT = "incidents.read_audit"
    READ_UPLOADS = "uploads.read"
    UPLOAD = "uploads.create"
    READ_ASSETS = "assets.read"
    WRITE_ASSETS = "assets.write"
    CONFIRM_RATINGS = "assets.confirm"  # agree with the business impact of an asset
    READ_CONFIGURATION = "configuration.read"
    READ_AUDIT = "audit.read"
    MANAGE_USERS = "users.manage"
    MANAGE_RULES = "detection.manage"  # switch a rule, mark expected activity
    WRITE_INTEL = "intel.write"  # indicators and decoys
    MANAGE_CONNECTORS = "connectors.manage"
    MANAGE_SOC = "soc.manage"  # playbooks, targets, workload of the team
    READ_COMPLIANCE = "compliance.read"
    READ_RISKS = "risks.read"
    WRITE_RISKS = "risks.write"  # put a risk on the register and choose its treatment
    SIGN_RISKS = "risks.sign"  # accept a risk, or close it: never the person who proposed it
    CONFIRM_BREACHES = "breaches.confirm"  # say that personal data was exposed: starts the clocks
    WRITE_GOVERNANCE = "governance.write"  # mappings, policies, regulations, AI models, options
    APPROVE_GOVERNANCE = "governance.approve"  # policies and AI models, never the writer
    RATE_BLIND = "ratings.give"  # judge the risk of masked incidents without ICD's level
    CONNECTOR_TOKEN = "connector_token"  # no session: the route checks the connector's own token


P = Permission
MATRIX: dict[Permission, frozenset[UserRole]] = {
    P.READ_INCIDENTS: frozenset({ANALYST, MANAGER, OWNER, AUDITOR}),
    P.READ_RAW: frozenset({ANALYST, MANAGER, AUDITOR}),
    P.DECIDE: frozenset({ANALYST}),
    P.CLOSE: frozenset({ANALYST, MANAGER}),
    P.WORK_CASES: frozenset({ANALYST, MANAGER}),
    P.EXPORT_REPORT: frozenset({ANALYST, MANAGER, AUDITOR}),
    P.RUN_ANALYSIS: frozenset({ANALYST, MANAGER}),
    P.READ_INCIDENT_AUDIT: frozenset({ANALYST, MANAGER, AUDITOR, ADMIN}),
    P.READ_UPLOADS: frozenset({ANALYST, MANAGER, AUDITOR, ADMIN}),
    P.UPLOAD: frozenset({ANALYST, ADMIN}),
    P.READ_ASSETS: frozenset({ANALYST, MANAGER, OWNER, AUDITOR, ADMIN}),
    P.WRITE_ASSETS: frozenset({OWNER, ADMIN}),
    P.CONFIRM_RATINGS: frozenset({OWNER}),
    P.READ_CONFIGURATION: frozenset({ANALYST, MANAGER, OWNER, AUDITOR, ADMIN}),
    P.READ_AUDIT: frozenset({AUDITOR, ADMIN}),
    P.MANAGE_USERS: frozenset({ADMIN}),
    P.MANAGE_RULES: frozenset({MANAGER}),
    P.WRITE_INTEL: frozenset({ANALYST, MANAGER}),
    P.MANAGE_CONNECTORS: frozenset({ADMIN}),
    P.MANAGE_SOC: frozenset({MANAGER}),
    P.READ_COMPLIANCE: frozenset({MANAGER, OWNER, AUDITOR, ADMIN}),
    P.READ_RISKS: frozenset({ANALYST, MANAGER, OWNER, AUDITOR}),
    P.WRITE_RISKS: frozenset({ANALYST, MANAGER, OWNER}),
    P.SIGN_RISKS: frozenset({OWNER}),
    P.CONFIRM_BREACHES: frozenset({MANAGER, OWNER}),
    P.WRITE_GOVERNANCE: frozenset({MANAGER, OWNER}),
    P.APPROVE_GOVERNANCE: frozenset({OWNER}),
    P.RATE_BLIND: frozenset({ANALYST, MANAGER, OWNER}),
}

ROUTES: dict[tuple[str, str], Permission] = {
    ("GET", "/health"): P.PUBLIC,
    ("POST", "/auth/login"): P.PUBLIC,
    ("POST", "/auth/logout"): P.PUBLIC,  # also ends a session that is no longer valid
    ("POST", "/auth/password"): P.SIGNED_IN,
    ("GET", "/me"): P.SIGNED_IN,
    ("GET", "/users"): P.MANAGE_USERS,
    ("POST", "/users"): P.MANAGE_USERS,
    ("PATCH", "/users/{username}"): P.MANAGE_USERS,
    ("GET", "/datasets"): P.READ_UPLOADS,
    ("POST", "/uploads"): P.UPLOAD,
    ("GET", "/uploads/{upload_id}"): P.READ_UPLOADS,
    ("GET", "/uploads/{upload_id}/events"): P.READ_RAW,
    ("GET", "/uploads/{upload_id}/ecs"): P.READ_RAW,
    ("GET", "/uploads/{upload_id}/quarantine"): P.READ_UPLOADS,
    ("GET", "/jobs/{job_id}"): P.READ_UPLOADS,
    ("GET", "/incidents"): P.READ_INCIDENTS,
    ("GET", "/incident-counts"): P.READ_INCIDENTS,
    ("GET", "/entity-risk"): P.READ_INCIDENTS,
    ("GET", "/incidents/{incident_id}"): P.READ_INCIDENTS,
    ("GET", "/incidents/{incident_id}/events"): P.READ_INCIDENTS,
    ("GET", "/incidents/{incident_id}/key-facts"): P.READ_INCIDENTS,
    ("GET", "/incidents/{incident_id}/evaluation"): P.READ_INCIDENTS,
    ("GET", "/incidents/{incident_id}/events/{event_id}/original"): P.READ_RAW,
    ("GET", "/incidents/{incident_id}/report"): P.READ_INCIDENTS,
    ("GET", "/incidents/{incident_id}/audit"): P.READ_INCIDENT_AUDIT,
    ("GET", "/incidents/{incident_id}/containments"): P.READ_INCIDENTS,
    ("GET", "/incidents/{incident_id}/decision"): P.READ_INCIDENTS,
    ("POST", "/incidents/{incident_id}/decisions"): P.DECIDE,
    ("POST", "/incidents/{incident_id}/close"): P.CLOSE,
    ("POST", "/incidents/{incident_id}/analysis"): P.RUN_ANALYSIS,
    ("GET", "/case-owners"): P.WORK_CASES,
    ("GET", "/incidents/{incident_id}/case"): P.READ_INCIDENTS,
    ("PUT", "/incidents/{incident_id}/case/assignee"): P.WORK_CASES,
    ("POST", "/incidents/{incident_id}/case/notes"): P.WORK_CASES,
    ("PUT", "/incidents/{incident_id}/case/verdict"): P.WORK_CASES,
    ("POST", "/incidents/{incident_id}/reopen"): P.CLOSE,
    ("GET", "/incidents/{incident_id}/related"): P.READ_INCIDENTS,
    ("POST", "/incidents/{incident_id}/report-export"): P.EXPORT_REPORT,
    ("GET", "/incidents/{incident_id}/response-preview"): P.READ_INCIDENTS,
    ("GET", "/incidents/{incident_id}/risk-after-response"): P.READ_INCIDENTS,
    ("GET", "/response-rules"): P.READ_INCIDENTS,
    ("GET", "/response-actions"): P.READ_INCIDENTS,
    ("GET", "/containments"): P.READ_INCIDENTS,
    ("GET", "/alerts"): P.READ_INCIDENTS,
    ("GET", "/alerts/{alert_id}"): P.READ_INCIDENTS,
    ("GET", "/detection/rules"): P.READ_CONFIGURATION,
    ("GET", "/response-windows/{incident_id}"): P.READ_INCIDENTS,
    ("WS", "/ws/response-windows"): P.READ_INCIDENTS,
    ("GET", "/scenarios"): P.READ_CONFIGURATION,
    ("GET", "/decisions/recent"): P.READ_INCIDENTS,
    ("GET", "/notifications"): P.READ_INCIDENTS,
    ("GET", "/assets"): P.READ_ASSETS,
    ("POST", "/assets"): P.WRITE_ASSETS,
    ("POST", "/assets/import"): P.WRITE_ASSETS,
    ("GET", "/assets/{asset_id}"): P.READ_ASSETS,
    ("PUT", "/assets/{asset_id}"): P.WRITE_ASSETS,
    ("GET", "/assets/{asset_id}/history"): P.READ_ASSETS,
    ("POST", "/assets/{asset_id}/confirmation"): P.CONFIRM_RATINGS,
    ("GET", "/assets/profile"): P.READ_ASSETS,
    ("GET", "/business-profile"): P.READ_ASSETS,
    ("PUT", "/business-profile/company"): P.WRITE_ASSETS,
    ("GET", "/audit/records"): P.READ_AUDIT,
    ("GET", "/audit/verification"): P.READ_AUDIT,
    ("GET", "/audit/exports/{sha256}"): P.READ_AUDIT,
    ("GET", "/events/search"): P.READ_RAW,
    ("GET", "/events/facets"): P.READ_RAW,
    ("GET", "/search"): P.SIGNED_IN,  # finds only what the role may open (app/soc/search.py)
    ("GET", "/file-changes"): P.READ_RAW,
    ("GET", "/detection/rule-states"): P.READ_CONFIGURATION,
    ("PUT", "/detection/rules/{rule_id}/state"): P.MANAGE_RULES,
    ("GET", "/detection/quality"): P.READ_INCIDENTS,
    ("GET", "/detection/coverage"): P.READ_CONFIGURATION,
    ("POST", "/detection/evaluate"): P.RUN_ANALYSIS,
    ("GET", "/expected-activity"): P.READ_INCIDENTS,
    ("POST", "/expected-activity"): P.MANAGE_RULES,
    ("POST", "/expected-activity/{entry_id}/end"): P.MANAGE_RULES,
    ("GET", "/indicators"): P.READ_INCIDENTS,
    ("POST", "/indicators"): P.WRITE_INTEL,
    ("PATCH", "/indicators/{indicator_id}"): P.WRITE_INTEL,
    ("POST", "/indicators/import"): P.WRITE_INTEL,
    ("GET", "/incidents/{incident_id}/context"): P.READ_INCIDENTS,
    ("GET", "/vulnerabilities"): P.READ_ASSETS,
    ("POST", "/vulnerabilities"): P.WRITE_ASSETS,
    ("PUT", "/vulnerabilities/{vulnerability_id}"): P.WRITE_ASSETS,
    ("PUT", "/vulnerabilities/{vulnerability_id}/verification"): P.WRITE_ASSETS,
    ("POST", "/vulnerabilities/import"): P.WRITE_ASSETS,
    ("GET", "/risk-register"): P.READ_RISKS,
    ("POST", "/risk-register"): P.WRITE_RISKS,
    ("POST", "/risk-register/{risk_id}/treatments"): P.WRITE_RISKS,
    ("POST", "/risk-register/{risk_id}/acceptance"): P.SIGN_RISKS,
    ("POST", "/risk-register/{risk_id}/closure"): P.SIGN_RISKS,
    ("GET", "/incidents/{incident_id}/work"): P.READ_INCIDENTS,
    ("POST", "/incidents/{incident_id}/tasks"): P.WORK_CASES,
    ("PUT", "/incidents/{incident_id}/tasks/{task_id}"): P.WORK_CASES,
    ("POST", "/incidents/{incident_id}/deadlines"): P.WORK_CASES,
    ("POST", "/incidents/{incident_id}/deadlines/{deadline_id}/met"): P.WORK_CASES,
    ("POST", "/incidents/{incident_id}/playbooks"): P.WORK_CASES,
    ("GET", "/incidents/{incident_id}/breach"): P.READ_INCIDENTS,
    ("POST", "/incidents/{incident_id}/breach"): P.CONFIRM_BREACHES,
    ("POST", "/incidents/{incident_id}/breach/withdrawal"): P.CONFIRM_BREACHES,
    ("GET", "/csirt"): P.READ_INCIDENTS,
    ("PUT", "/csirt/{role}"): P.MANAGE_SOC,
    ("GET", "/incidents/{incident_id}/review"): P.READ_INCIDENTS,
    ("PUT", "/incidents/{incident_id}/review"): P.WORK_CASES,
    ("POST", "/incidents/{incident_id}/review/approval"): P.MANAGE_SOC,
    ("GET", "/incidents/{incident_id}/grc-record"): P.EXPORT_REPORT,
    ("GET", "/metrics/response-times"): P.READ_INCIDENTS,
    ("GET", "/playbooks"): P.READ_CONFIGURATION,
    ("GET", "/playbooks/{playbook_id}"): P.READ_CONFIGURATION,
    ("POST", "/playbooks"): P.MANAGE_SOC,
    ("PUT", "/playbooks/{playbook_id}"): P.MANAGE_SOC,
    ("GET", "/shifts"): P.READ_INCIDENTS,
    ("POST", "/shifts"): P.WORK_CASES,
    ("GET", "/saved-views"): P.SIGNED_IN,
    ("POST", "/saved-views"): P.SIGNED_IN,
    ("DELETE", "/saved-views/{view_id}"): P.SIGNED_IN,
    ("GET", "/metrics/operations"): P.READ_CONFIGURATION,
    ("GET", "/metrics/insights"): P.READ_INCIDENTS,
    ("GET", "/metrics/team"): P.MANAGE_SOC,
    ("GET", "/sla"): P.READ_INCIDENTS,
    ("PUT", "/sla/targets"): P.MANAGE_SOC,
    ("GET", "/reports/digest"): P.READ_INCIDENTS,
    ("GET", "/attack-graph"): P.READ_INCIDENTS,
    ("GET", "/campaigns"): P.READ_INCIDENTS,
    ("GET", "/connectors"): P.READ_CONFIGURATION,
    ("POST", "/connectors"): P.MANAGE_CONNECTORS,
    ("PATCH", "/connectors/{connector_id}"): P.MANAGE_CONNECTORS,
    ("POST", "/connectors/{connector_id}/token"): P.MANAGE_CONNECTORS,
    ("POST", "/connectors/{connector_id}/test"): P.MANAGE_CONNECTORS,
    ("POST", "/ingest/{connector_id}"): P.CONNECTOR_TOKEN,
    ("GET", "/setup"): P.READ_CONFIGURATION,
    ("GET", "/advice"): P.READ_CONFIGURATION,
    ("GET", "/compliance"): P.READ_COMPLIANCE,
    ("GET", "/governance"): P.READ_COMPLIANCE,
    ("POST", "/governance/links"): P.WRITE_GOVERNANCE,
    ("GET", "/governance/mappings"): P.READ_COMPLIANCE,
    ("POST", "/governance/mappings"): P.WRITE_GOVERNANCE,
    ("POST", "/governance/mappings/decision"): P.WRITE_GOVERNANCE,
    ("GET", "/governance/regulations"): P.READ_COMPLIANCE,
    ("POST", "/governance/regulations"): P.WRITE_GOVERNANCE,
    ("GET", "/governance/regulations/{regulation_id}"): P.READ_COMPLIANCE,
    ("POST", "/governance/regulations/{regulation_id}/review"): P.WRITE_GOVERNANCE,
    ("GET", "/governance/policies"): P.READ_COMPLIANCE,
    ("POST", "/governance/policies"): P.WRITE_GOVERNANCE,
    ("PUT", "/governance/policies/{policy_id}"): P.WRITE_GOVERNANCE,
    ("POST", "/governance/policies/{policy_id}/approval"): P.APPROVE_GOVERNANCE,
    ("GET", "/governance/ai-models"): P.READ_COMPLIANCE,
    ("PUT", "/governance/ai-models"): P.WRITE_GOVERNANCE,
    ("POST", "/governance/ai-models/approval"): P.APPROVE_GOVERNANCE,
    ("GET", "/governance/budget"): P.READ_COMPLIANCE,
    ("POST", "/governance/options"): P.WRITE_GOVERNANCE,
    ("DELETE", "/governance/options/{option_id}"): P.WRITE_GOVERNANCE,
    ("GET", "/governance/recovery-sites"): P.READ_COMPLIANCE,
    ("POST", "/governance/contract-check"): P.READ_COMPLIANCE,
    ("GET", "/rating-rounds"): P.READ_RISKS,
    ("POST", "/rating-rounds"): P.MANAGE_SOC,
    ("GET", "/rating-rounds/{round_id}"): P.RATE_BLIND,
    ("PUT", "/rating-rounds/{round_id}/ratings/{number}"): P.RATE_BLIND,
    ("POST", "/rating-rounds/{round_id}/end"): P.MANAGE_SOC,
    ("GET", "/rating-rounds/{round_id}/results"): P.READ_RISKS,
    ("GET", "/access-review"): P.READ_COMPLIANCE,
    ("POST", "/access-review"): P.MANAGE_USERS,
    ("GET", "/incidents/{incident_id}/copilot"): P.READ_INCIDENTS,
    ("POST", "/incidents/{incident_id}/copilot"): P.RUN_ANALYSIS,
}

# Read by open pages on a timer. They do not keep a session alive that nobody is using.
BACKGROUND_READS = frozenset(
    {
        ("GET", "/me"),
        ("GET", "/notifications"),
        ("GET", "/jobs/{job_id}"),
        ("GET", "/response-windows/{incident_id}"),
        ("WS", "/ws/response-windows"),
    }
)


def allowed(role: UserRole, permission: Permission) -> bool:
    if permission in (P.PUBLIC, P.SIGNED_IN):
        return True
    return role in MATRIX.get(permission, frozenset())


def permissions_of(role: UserRole) -> list[Permission]:
    return sorted(p for p, roles in MATRIX.items() if role in roles)
