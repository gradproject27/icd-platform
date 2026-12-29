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
    READ_CONFIGURATION = "configuration.read"
    READ_AUDIT = "audit.read"
    MANAGE_USERS = "users.manage"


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
    P.READ_CONFIGURATION: frozenset({ANALYST, MANAGER, OWNER, AUDITOR, ADMIN}),
    P.READ_AUDIT: frozenset({AUDITOR, ADMIN}),
    P.MANAGE_USERS: frozenset({ADMIN}),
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
    ("GET", "/audit/records"): P.READ_AUDIT,
    ("GET", "/audit/verification"): P.READ_AUDIT,
    ("GET", "/audit/exports/{sha256}"): P.READ_AUDIT,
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
