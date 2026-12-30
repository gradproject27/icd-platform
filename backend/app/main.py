from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse

from app.api import errors
from app.api.alerts import router as alert_router
from app.api.assets import business as business_router
from app.api.assets import router as asset_router
from app.api.audit import router as audit_router
from app.api.cases import router as case_router
from app.api.incidents import router as incident_router
from app.api.responses import router as response_router
from app.api.routes import router
from app.api.schemas import ErrorCode
from app.auth.access import auth_mode, authorize, warn_about_mode
from app.auth.routes import router as auth_router
from app.db import check_database
from app.grc import controls, documents, planning
from app.settings import get_settings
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

warn_about_mode()
# The interactive documentation is not behind the login, so it exists only in dev mode.
_docs = {} if auth_mode() == "dev" else {"docs_url": None, "redoc_url": None, "openapi_url": None}
# Every route is checked in one place, app/auth/access.py; a route it does not know is refused.
app = FastAPI(title="ICD API", version="0.3.0", dependencies=[Depends(authorize)], **_docs)
errors.install(app)
app.include_router(router)
app.include_router(incident_router)
app.include_router(auth_router)
app.include_router(alert_router)
app.include_router(case_router)
app.include_router(response_router)
app.include_router(asset_router)
app.include_router(business_router)
app.include_router(audit_router)
for _module in (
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
    controls,
    documents,
    planning,
):
    app.include_router(_module.router)

# Multipart framing around the file; a request bigger than the limit plus this is refused
# before its body is read.
MULTIPART_OVERHEAD_BYTES = 64 * 1024


@app.middleware("http")
async def refuse_oversized_uploads(request: Request, call_next):
    length = request.headers.get("content-length")
    if request.method == "POST" and request.url.path == "/uploads" and length and length.isdigit():
        limit = get_settings().max_upload_bytes
        if int(length) > limit + MULTIPART_OVERHEAD_BYTES:
            return errors.error_response(
                413,
                ErrorCode.FILE_TOO_LARGE,
                f"The file is larger than the {limit // (1024 * 1024)} MB limit.",
            )
    return await call_next(request)


@app.get("/health")
def health() -> JSONResponse:
    if check_database():
        return JSONResponse({"status": "ok", "database": "ok"})
    return JSONResponse({"status": "degraded", "database": "unavailable"}, status_code=503)
