"""Asset register endpoints (P0-07). Permissions: app/auth/permissions.py."""

from typing import Annotated

from fastapi import APIRouter, File, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import ValidationError

from app.api.errors import ApiException
from app.api.incidents import EngineDep
from app.api.schemas import ErrorCode
from app.assets.schemas import (
    Asset,
    AssetCreate,
    AssetHistory,
    AssetPage,
    AssetProfiles,
    AssetUpdate,
    BusinessOverview,
    Company,
    CompanyInput,
    ConfirmRequest,
    ImportResult,
)
from app.assets.store import (
    MAX_IMPORT_BYTES,
    AssetExists,
    AssetNotFound,
    BrokenDependency,
    IdentifierTaken,
    NothingToConfirm,
    StaleVersion,
    confirm_rating,
    create_asset,
    describe,
    get_asset,
    history,
    import_csv,
    list_assets,
    overview,
    published_profiles,
    save_company,
    update_asset,
)
from app.auth.access import CurrentIdentity
from app.db import get_engine
from app.incidents.rerate import rerate_asset
from app.jobs.queue import utcnow
from app.settings import get_settings

router = APIRouter(prefix="/assets")
business = APIRouter(prefix="/business-profile")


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
    except (AssetExists, IdentifierTaken, BrokenDependency) as exc:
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


@router.get("/profile", response_model=AssetProfiles)
def get_profiles() -> AssetProfiles:
    """Every asset with its tier, recovery limits and standards, for a GRC or other tool."""
    return published_profiles(get_engine())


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
    except (StaleVersion, IdentifierTaken, BrokenDependency) as exc:
        raise _conflict(exc) from None
    except ValidationError as exc:  # the change does not fit the stored business profile
        raise ApiException(422, ErrorCode.VALIDATION_ERROR, describe(exc)) from None


@router.get("/{asset_id}/history", response_model=AssetHistory)
def get_history(asset_id: str) -> AssetHistory:
    try:
        return AssetHistory(items=history(get_engine(), asset_id))
    except AssetNotFound:
        raise _missing(asset_id) from None


@router.post("/{asset_id}/confirmation", response_model=Asset)
def post_confirmation(
    asset_id: str, body: ConfirmRequest, who: CurrentIdentity, response: EngineDep
) -> Asset:
    """The Risk Owner agrees with the impact that the business profile gives. The undecided
    incidents on the asset are rated again with it."""
    now = utcnow()
    try:
        return confirm_rating(
            get_engine(), asset_id, body.version, body.note, now, who.user, who.role,
            then=lambda session, asset: rerate_asset(
                session, asset, now, response, get_settings().job_max_attempts
            ),
        )  # fmt: skip
    except AssetNotFound:
        raise _missing(asset_id) from None
    except (StaleVersion, NothingToConfirm) as exc:
        raise _conflict(exc) from None


@business.get("", response_model=BusinessOverview)
def get_overview() -> BusinessOverview:
    return overview(get_engine())


@business.put("/company", response_model=Company)
def put_company(body: CompanyInput, who: CurrentIdentity) -> Company:
    return save_company(get_engine(), body, utcnow(), who.user, who.role)
