"""Asset register endpoints (P0-07). Permissions: app/auth/permissions.py."""

from typing import Annotated

from fastapi import APIRouter, File, Query, UploadFile
from fastapi.concurrency import run_in_threadpool

from app.api.errors import ApiException
from app.api.schemas import ErrorCode
from app.assets.schemas import (
    Asset,
    AssetCreate,
    AssetHistory,
    AssetPage,
    AssetUpdate,
    ImportResult,
)
from app.assets.store import (
    MAX_IMPORT_BYTES,
    AssetExists,
    AssetNotFound,
    IdentifierTaken,
    StaleVersion,
    create_asset,
    get_asset,
    history,
    import_csv,
    list_assets,
    update_asset,
)
from app.auth.access import CurrentIdentity
from app.db import get_engine
from app.jobs.queue import utcnow

router = APIRouter(prefix="/assets")


def _missing(asset_id: str) -> ApiException:
    return ApiException(404, ErrorCode.NOT_FOUND, f"No asset with ID {asset_id} exists.")


def _conflict(exc: ValueError) -> ApiException:
    text = str(exc)
    return ApiException(409, ErrorCode.CONFLICT, text[:1].upper() + text[1:] + ".")


@router.get("", response_model=AssetPage)
def get_assets(
    q: Annotated[str | None, Query(max_length=200)] = None,
    tier: Annotated[int | None, Query(ge=1, le=4)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AssetPage:
    items, total = list_assets(get_engine(), search=q, tier=tier, limit=limit, offset=offset)
    return AssetPage(items=items, total=total, limit=limit, offset=offset)


@router.post("", status_code=201, response_model=Asset)
def post_asset(body: AssetCreate, who: CurrentIdentity) -> Asset:
    try:
        return create_asset(get_engine(), body, utcnow(), who.user, who.role)
    except (AssetExists, IdentifierTaken) as exc:
        raise _conflict(exc) from None


@router.post("/import", response_model=ImportResult)
async def post_import(
    who: CurrentIdentity,
    file: Annotated[UploadFile, File(description="CSV; columns in docs/asset-register.md.")],
    dry_run: Annotated[bool, Query(description="Check the file and change nothing.")] = False,
) -> ImportResult:
    content = await file.read(MAX_IMPORT_BYTES + 1)
    return await run_in_threadpool(
        import_csv, get_engine(), content, utcnow(), who.user, who.role, dry_run=dry_run
    )


@router.get("/{asset_id}", response_model=Asset)
def get_one(asset_id: str) -> Asset:
    try:
        return get_asset(get_engine(), asset_id)
    except AssetNotFound:
        raise _missing(asset_id) from None


@router.put("/{asset_id}", response_model=Asset)
def put_asset(asset_id: str, body: AssetUpdate, who: CurrentIdentity) -> Asset:
    try:
        return update_asset(
            get_engine(), asset_id, body, body.version, utcnow(), who.user, who.role
        )
    except AssetNotFound:
        raise _missing(asset_id) from None
    except (StaleVersion, IdentifierTaken) as exc:
        raise _conflict(exc) from None


@router.get("/{asset_id}/history", response_model=AssetHistory)
def get_history(asset_id: str) -> AssetHistory:
    try:
        return AssetHistory(items=history(get_engine(), asset_id))
    except AssetNotFound:
        raise _missing(asset_id) from None
