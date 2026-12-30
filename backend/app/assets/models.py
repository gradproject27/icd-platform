"""Asset register tables (migration 0012).

`assets` holds the current values and `asset_identifiers` the host names and addresses, each with
the time it was valid, so an old event is matched to the asset that held the address then.
`asset_revisions` keeps every earlier version and is append-only.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

Timestamp = DateTime(timezone=True)


class AssetRow(Base):
    __tablename__ = "assets"
    __table_args__ = (
        CheckConstraint("criticality_tier BETWEEN 1 AND 4", name="assets_tier"),
        CheckConstraint("version >= 1", name="assets_version"),
    )

    asset_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    owner: Mapped[str] = mapped_column(Text)
    business_function: Mapped[str] = mapped_column(Text)
    criticality_tier: Mapped[int] = mapped_column(Integer)
    environment: Mapped[str] = mapped_column(String(32))
    protected: Mapped[bool] = mapped_column(Boolean)
    recovery_time_minutes: Mapped[int | None] = mapped_column(Integer)
    recovery_point_minutes: Mapped[int | None] = mapped_column(Integer)
    # Migration 0018: BusinessProfile, and the last Confirmation by the Risk Owner.
    profile: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    confirmation: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    version: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(Timestamp)
    updated_at: Mapped[datetime] = mapped_column(Timestamp)
    updated_by: Mapped[str] = mapped_column(String(128))


class CompanyRow(Base):
    """The one organisation this installation protects."""

    __tablename__ = "company"
    __table_args__ = (CheckConstraint("company_id = 1", name="company_only_one"),)

    company_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(Text)
    sector: Mapped[str] = mapped_column(Text)
    size: Mapped[str] = mapped_column(String(16))
    updated_at: Mapped[datetime] = mapped_column(Timestamp)
    updated_by: Mapped[str] = mapped_column(String(128))


class AssetIdentifierRow(Base):
    __tablename__ = "asset_identifiers"
    __table_args__ = (
        CheckConstraint("kind IN ('hostname', 'ip')", name="asset_identifiers_kind"),
        CheckConstraint(
            "valid_to IS NULL OR valid_from IS NULL OR valid_to > valid_from",
            name="asset_identifiers_validity",
        ),
        Index("asset_identifiers_lookup", "kind", "value"),
    )

    identifier_id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    asset_id: Mapped[str] = mapped_column(ForeignKey("assets.asset_id"), index=True)
    kind: Mapped[str] = mapped_column(String(16))
    value: Mapped[str] = mapped_column(Text)  # lower-case host name, or canonical address
    # A fixed address: the only kind of address that identifies an asset by itself.
    fixed: Mapped[bool] = mapped_column(Boolean)
    valid_from: Mapped[datetime | None] = mapped_column(Timestamp)  # null: no known start
    valid_to: Mapped[datetime | None] = mapped_column(Timestamp)


class AssetRevisionRow(Base):
    """One row per version of an asset. A trigger refuses UPDATE and DELETE."""

    __tablename__ = "asset_revisions"

    asset_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String(16))  # manual, csv or confirmation
    changed_by: Mapped[str] = mapped_column(String(128))
    changed_at: Mapped[datetime] = mapped_column(Timestamp)
    data: Mapped[dict[str, Any]] = mapped_column(JSONB)
