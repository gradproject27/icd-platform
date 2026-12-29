"""File changes that Wazuh's integrity monitoring reported. ICD has no agent of its own."""

from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.access import CurrentIdentity, audit_raw_view
from app.contracts.common import Id, NonEmptyStr, UtcDatetime, _Contract
from app.db import get_engine
from app.models import EventRow
from app.soc.common import Count, Hours, since

router = APIRouter()


class FileChange(_Contract):
    upload_id: Id
    event_id: Id
    timestamp: UtcDatetime
    host: str | None
    path: NonEmptyStr
    change: str | None = Field(description="added, modified or deleted, as Wazuh wrote it.")
    changed_by: str | None
    sha256: str | None = Field(description="Of the file after the change.")
    suspicious: bool


class FileChangePage(_Contract):
    items: list[FileChange]
    total: Count
    by_change: dict[str, Count]
    limit: Count
    offset: Count


@router.get("/file-changes", response_model=FileChangePage)
def file_changes(
    who: CurrentIdentity,
    q: Annotated[
        str | None, Query(max_length=300, description="Part of the path, or a host.")
    ] = None,
    hours: Hours = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> FileChangePage:
    extra = EventRow.data["extra_fields"]
    path = extra["file_path"].astext
    where = [EventRow.dataset_id == "wazuh-alerts", path.is_not(None)]
    if (first := since(hours)) is not None:
        where.append(EventRow.timestamp >= first)
    if q and (text := q.strip()):
        where.append(path.icontains(text, autoescape=True) | (EventRow.host == text))
    kind = func.coalesce(extra["file_change"].astext, "unknown")
    with Session(get_engine()) as session:
        counts = dict(
            session.execute(select(kind, func.count()).where(*where).group_by(kind)).all()
        )
        rows = session.scalars(
            select(EventRow)
            .where(*where)
            .order_by(EventRow.timestamp.desc(), EventRow.event_id)
            .limit(limit)
            .offset(offset)
        ).all()
    if rows:
        audit_raw_view(who, {"file_changes": len(rows), "search": (q or "")[:200]})
    return FileChangePage(
        items=[
            FileChange(
                upload_id=row.upload_id,
                event_id=row.event_id,
                timestamp=row.timestamp,
                host=row.host,
                path=row.data["extra_fields"]["file_path"],
                change=row.data["extra_fields"].get("file_change"),
                changed_by=row.data["extra_fields"].get("file_user"),
                sha256=row.data["extra_fields"].get("file_sha256"),
                suspicious=row.suspicious,
            )
            for row in rows
        ],
        total=sum(counts.values()),
        by_change=counts,
        limit=limit,
        offset=offset,
    )
