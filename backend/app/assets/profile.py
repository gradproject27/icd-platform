"""The business profile of an asset, and the impact that follows from it (risk update, step 2).

A person enters facts: the service, the kind of data, the damage wrong data would do, and the
recovery limits. Fixed rules turn them into one of five NIST SP 800-30 levels for confidentiality,
integrity and availability; the impact is the highest of the three (FIPS 199 high-water mark).
Nothing here changes a risk score yet: the score still reads the tier (risk.toml).
"""

from collections.abc import Iterable, Mapping
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

RULES_VERSION = "impact-v1"


class Level(StrEnum):
    VERY_LOW = "very_low"
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    VERY_HIGH = "very_high"


LEVELS = list(Level)  # lowest first

DataClass = Literal[
    "payment",
    "customer_personal",
    "staff_personal",
    "credentials",
    "limited_personal",
    "internal",
    "encrypted_copies",
    "public",
    "synthetic",
]
CONFIDENTIALITY: dict[str, Level] = {
    "payment": Level.VERY_HIGH,
    "customer_personal": Level.VERY_HIGH,  # the personal data of all customers
    "staff_personal": Level.HIGH,
    "credentials": Level.HIGH,
    "limited_personal": Level.MODERATE,  # names and addresses only
    "internal": Level.MODERATE,
    "encrypted_copies": Level.MODERATE,
    "public": Level.LOW,
    "synthetic": Level.VERY_LOW,
}
# The longest downtime allowed, in minutes, for each level; longer than all of them is very low.
AVAILABILITY = (
    (60, Level.VERY_HIGH),
    (240, Level.HIGH),
    (1_440, Level.MODERATE),
    (4_320, Level.LOW),
)
TIERS = {Level.VERY_HIGH: 1, Level.HIGH: 2, Level.MODERATE: 3, Level.LOW: 4, Level.VERY_LOW: 4}

MAX_MINUTES = 5_256_000  # ten years
Minutes = Annotated[int, Field(ge=0, le=MAX_MINUTES)]
Service = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Standard = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80, pattern=r"^[^;]+$")
]
AssetRef = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")]


class _Shape(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BusinessProfile(_Shape):
    """What a person enters. The recovery time (RTO) and point (RPO) are the asset's own."""

    service: Service = Field(description="The business service it belongs to, such as Payments.")
    data_class: DataClass = Field(description="The most sensitive data it holds.")
    integrity: Level = Field(description="The damage that wrong or changed data would cause.")
    catch_up_minutes: Minutes = Field(description="WRT: time to check and catch up afterwards.")
    max_downtime_minutes: Minutes = Field(
        ge=1, description="MTD: the longest the business can be without it."
    )
    copy_interval_minutes: Minutes = Field(description="How often its data is copied.")
    depends_on: list[AssetRef] = Field(
        default_factory=list, max_length=64, description="Assets it cannot work without."
    )
    standards: list[Standard] = Field(default_factory=list, max_length=64)

    @field_validator("depends_on", "standards")
    @classmethod
    def _sorted(cls, value: list[str]) -> list[str]:
        return sorted(set(value))


class ImpactRating(_Shape):
    """Worked out by code from the profile, never typed in."""

    confidentiality: Level
    integrity: Level
    availability: Level
    impact: Level = Field(description="The highest of the three.")
    tier: int = Field(ge=1, le=4)
    rules_version: str = RULES_VERSION


def rate(profile: BusinessProfile) -> ImpactRating:
    downtime = profile.max_downtime_minutes
    availability = next((lv for most, lv in AVAILABILITY if downtime <= most), Level.VERY_LOW)
    parts = (CONFIDENTIALITY[profile.data_class], profile.integrity, availability)
    impact = max(parts, key=LEVELS.index)
    return ImpactRating(
        confidentiality=parts[0],
        integrity=parts[1],
        availability=parts[2],
        impact=impact,
        tier=TIERS[impact],
    )


def problems(
    profile: BusinessProfile, recovery_time: int | None, recovery_point: int | None, tier: int
) -> list[str]:
    """What is wrong with one profile by itself. A profile is complete or it is refused."""
    found = []
    if recovery_time is None or recovery_point is None:
        return ["a business profile needs a recovery time and a recovery point"]
    needed = recovery_time + profile.catch_up_minutes
    if needed > profile.max_downtime_minutes:
        found.append(
            f"recovery time {recovery_time} + catch-up time {profile.catch_up_minutes} = {needed} "
            f"minutes, above the maximum downtime of {profile.max_downtime_minutes}"
        )
    if profile.copy_interval_minutes > recovery_point:
        found.append(
            f"data is copied every {profile.copy_interval_minutes} minutes, but only "
            f"{recovery_point} minutes of data may be lost (recovery point)"
        )
    if (rated := rate(profile)).tier != tier:
        found.append(
            f"the profile gives {rated.impact.value.replace('_', ' ')} impact, "
            f"which is tier {rated.tier}, not tier {tier}"
        )
    return found


def broken_dependencies(
    profiles: Mapping[str, BusinessProfile | None], changed: Iterable[str]
) -> list[tuple[str, str, str]]:
    """(asset, the asset it needs, what is wrong), for the links that touch a changed asset."""
    changed, found = set(changed), []
    for asset_id, profile in profiles.items():
        for needed in profile.depends_on if profile else ():
            if asset_id not in changed and needed not in changed:
                continue
            if needed == asset_id:
                text = f"{asset_id} cannot depend on itself"
            elif needed not in profiles:
                text = f"{asset_id} depends on {needed}, which is not in the asset register"
            elif (other := profiles[needed]) is None:
                text = f"{asset_id} depends on {needed}, which has no business profile"
            elif other.max_downtime_minutes > profile.max_downtime_minutes:
                text = (
                    f"{asset_id} may be down for {profile.max_downtime_minutes} minutes, but "
                    f"depends on {needed}, which may be down for {other.max_downtime_minutes}"
                )
            else:
                continue
            found.append((asset_id, needed, text))
    return found


def stopped_by(profiles: Mapping[str, BusinessProfile | None]) -> dict[str, list[str]]:
    """For every asset, the assets that stop working when it stops, directly or through others."""
    direct: dict[str, set[str]] = {}
    for asset_id, profile in profiles.items():
        for needed in profile.depends_on if profile else ():
            direct.setdefault(needed, set()).add(asset_id)
    result = {}
    for asset_id in profiles:
        reached: set[str] = set()
        waiting = [asset_id]
        while waiting:
            new = direct.get(waiting.pop(), set()) - reached - {asset_id}
            reached |= new
            waiting.extend(new)
        result[asset_id] = sorted(reached)
    return result
