"""Shapes of the asset register (P0-07)."""

import ipaddress
import re
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.assets.profile import BusinessProfile, ImpactRating, Level, problems
from app.contracts.common import UtcDatetime

AssetId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Environment = Literal["production", "staging", "development", "test", "other"]
HOSTNAME = re.compile(r"^(?=.{1,253}$)[a-z0-9_]([a-z0-9_-]{0,62})(\.[a-z0-9_]([a-z0-9_-]{0,62}))*$")


def normalize_hostname(value: str) -> str:
    """Host names are compared trimmed, lower-case and without the final dot."""
    return value.strip().lower().rstrip(".")


class _Shape(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AssetIdentifier(_Shape):
    kind: Literal["hostname", "ip"]
    value: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=253)]
    fixed: bool = Field(
        default=False,
        description="For an address: it is assigned to this asset only (static or reserved). An "
        "address that is not fixed never identifies an asset by itself.",
    )
    valid_from: UtcDatetime | None = Field(
        default=None,
        description="Start of validity, UTC. null = no known start, or, when another asset held "
        "the name before, from the moment that ended.",
    )
    valid_to: UtcDatetime | None = Field(
        default=None, description="End of validity, UTC (exclusive); null = still valid."
    )

    @model_validator(mode="after")
    def _normalize(self) -> Self:
        if self.kind == "ip":
            try:
                self.value = str(ipaddress.ip_address(self.value))
            except ValueError:
                raise ValueError(f"{self.value!r} is not an IP address") from None
        else:
            self.value = normalize_hostname(self.value)
            if not HOSTNAME.match(self.value):
                raise ValueError(f"{self.value!r} is not a host name")
            self.fixed = True
        if self.valid_from and self.valid_to and self.valid_to <= self.valid_from:
            raise ValueError("valid_to must be after valid_from")
        return self


class AssetInput(_Shape):
    """What a person enters for one asset."""

    owner: Text
    business_function: Text
    criticality_tier: int = Field(ge=1, le=4, description="1 = most critical, 4 = least.")
    environment: Environment
    protected: bool = Field(
        default=False, description="Never isolated, blocked or disabled automatically."
    )
    recovery_time_minutes: int | None = Field(default=None, ge=0, le=5_256_000)
    recovery_point_minutes: int | None = Field(default=None, ge=0, le=5_256_000)
    profile: BusinessProfile | None = Field(
        default=None, description="Business facts behind the impact; null until entered."
    )
    identifiers: list[AssetIdentifier] = Field(min_length=1, max_length=64)

    @field_validator("identifiers")
    @classmethod
    def _unique(cls, value: list[AssetIdentifier]) -> list[AssetIdentifier]:
        for i, a in enumerate(value):
            for b in value[i + 1 :]:
                if (a.kind, a.value) == (b.kind, b.value) and _overlap(a, b):
                    raise ValueError(f"{a.value} is listed twice for the same time")
        return value


def _overlap(a: AssetIdentifier, b: AssetIdentifier) -> bool:
    starts_before_end = b.valid_to is None or a.valid_from is None or a.valid_from < b.valid_to
    ends_after_start = a.valid_to is None or b.valid_from is None or b.valid_from < a.valid_to
    return starts_before_end and ends_after_start


class _Entered(AssetInput):
    """Checked when a person enters it, never when it is read: a later change of the rules must not
    make a stored asset unreadable."""

    @model_validator(mode="after")
    def _profile_holds(self) -> Self:
        if self.profile is not None:
            found = problems(
                self.profile,
                self.recovery_time_minutes,
                self.recovery_point_minutes,
                self.criticality_tier,
            )
            if found:
                raise ValueError("; ".join(found))
        return self


class AssetCreate(_Entered):
    asset_id: AssetId

    @field_validator("asset_id")
    @classmethod
    def _not_an_address_of_the_api(cls, value: str) -> str:
        if value.lower() in ("profile", "import"):
            raise ValueError(f"{value!r} is reserved")
        return value


class AssetUpdate(_Entered):
    """Leaving `profile` out keeps the stored one; null takes it away."""

    version: int = Field(ge=1, description="The version being changed; refused when it is old.")


class Confirmation(_Shape):
    """The Risk Owner's agreement with a rating, as it was then."""

    confirmed_by: str
    confirmed_at: UtcDatetime
    note: str
    rating: ImpactRating


RatingStatus = Literal["none", "unconfirmed", "changed", "confirmed"]


class Asset(AssetInput):
    asset_id: AssetId
    rating: ImpactRating | None = Field(
        default=None, description="Worked out from the profile; null without one."
    )
    rating_status: RatingStatus = Field(
        default="none",
        description="none: no profile. unconfirmed: never confirmed. changed: the rating is not "
        "the one that was confirmed. confirmed: the Risk Owner agreed with this rating.",
    )
    confirmation: Confirmation | None = Field(default=None, description="The last one.")
    version: int
    created_at: UtcDatetime
    updated_at: UtcDatetime
    updated_by: str


class ConfirmRequest(_Shape):
    version: int = Field(ge=1, description="The version that was reviewed; refused when it is old.")
    note: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1_000)
    ] = Field(description="Why the rating is right.")


class AssetPage(_Shape):
    items: list[Asset]
    total: int
    limit: int
    offset: int


class AssetRevision(_Shape):
    version: int
    source: str
    changed_by: str
    changed_at: UtcDatetime
    asset: dict


class AssetHistory(_Shape):
    items: list[AssetRevision]


class CompanyInput(_Shape):
    name: Text
    sector: Text
    size: Literal["small", "medium", "large"]


class Company(CompanyInput):
    updated_at: UtcDatetime
    updated_by: str


class ServiceAsset(_Shape):
    asset_id: str
    business_function: str
    criticality_tier: int
    impact: Level
    rating_status: RatingStatus
    stops: list[str] = Field(description="Assets that stop when this one stops.")


class ServiceSummary(_Shape):
    service: str
    impact: Level = Field(description="The highest impact of its assets.")
    assets: list[ServiceAsset]


class BusinessOverview(_Shape):
    """The company, its services and what a person still has to do."""

    company: Company | None
    services: list[ServiceSummary]
    without_profile: list[str]
    waiting_for_confirmation: list[str]
    single_points_of_failure: list[str] = Field(
        description="Assets that two or more others cannot work without."
    )


class ProfileEntry(_Shape):
    """One asset for other tools (a GRC platform, for example)."""

    asset_id: str
    hostname: str | None
    ip_or_url: str | None
    service: str | None
    criticality_tier: int
    impact: Level | None
    rating_status: RatingStatus
    mtd_minutes: int | None
    rpo_minutes: int | None
    applicable_standards: list[str]


class AssetProfiles(_Shape):
    items: list[ProfileEntry]


class ImportProblem(_Shape):
    line: int
    message: str


class ImportResult(_Shape):
    """A CSV import is all or nothing: with a problem, nothing is written."""

    applied: bool
    created: int
    updated: int
    unchanged: int
    problems: list[ImportProblem]


class AssetMatch(_Shape):
    """Which asset something is, how that was decided, and how far it can be relied on."""

    status: Literal["matched", "uncertain", "ambiguous", "unknown"] = Field(
        description="matched: a host name or a fixed address valid at that time. uncertain: only "
        "an address that may change hands. ambiguous: the names point to different assets."
    )
    explanation: str
    asset_id: str | None = None
    asset_version: int | None = None
    owner: str | None = None
    business_function: str | None = None
    criticality_tier: int | None = None
    environment: str | None = None
    protected: bool = False
    impact_confirmed: bool | None = Field(
        default=None,
        description="The Risk Owner has confirmed the present impact of the asset; null when no "
        "asset is certain, or the match was stored before ICD kept this.",
    )


class RatedAsset(AssetMatch):
    """A match as stored with a risk assessment."""

    name: str = Field(description="The host or address in the events that was looked up.")
