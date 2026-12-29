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


class AssetCreate(AssetInput):
    asset_id: AssetId


class AssetUpdate(AssetInput):
    version: int = Field(ge=1, description="The version being changed; refused when it is old.")


class Asset(AssetInput):
    asset_id: AssetId
    version: int
    created_at: UtcDatetime
    updated_at: UtcDatetime
    updated_by: str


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


class RatedAsset(AssetMatch):
    """A match as stored with a risk assessment."""

    name: str = Field(description="The host or address in the events that was looked up.")
