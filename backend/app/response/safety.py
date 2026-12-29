"""The response safety gate (P0-08): what the system may do without a person.

It decides only about AUTOMATIC steps, all of them simulated: the isolation when a window opens
and the scenario when a window expires. The answer is no unless everything says yes: a matched
asset, not protected, in a tier the policy names, with an impact that the Risk Owner has confirmed.
No answer, no asset or doubt means a person decides. The AI has no part in it.
"""

import ipaddress
from dataclasses import dataclass
from enum import StrEnum

from app.assets.schemas import AssetMatch
from app.response.config import ResponseConfig
from app.response.targets import Targets


class SafetyReason(StrEnum):
    NO_TARGET = "no_target"
    PROTECTED_ASSET = "protected_asset"
    PROTECTED_NETWORK = "protected_network"
    CRITICAL_ASSET = "critical_asset"
    ASSET_UNKNOWN = "asset_unknown"
    ASSET_UNCERTAIN = "asset_uncertain"
    IMPACT_UNCONFIRMED = "impact_unconfirmed"


@dataclass(frozen=True)
class SafetyVerdict:
    asset: AssetMatch
    reasons: tuple[SafetyReason, ...]
    config_version: str

    @property
    def automatic_allowed(self) -> bool:
        return not self.reasons

    @property
    def needs_reason(self) -> bool:
        """A person acting on this target must write down why."""
        return bool(
            {
                SafetyReason.PROTECTED_ASSET,
                SafetyReason.PROTECTED_NETWORK,
                SafetyReason.CRITICAL_ASSET,
            }
            & set(self.reasons)
        )

    def as_details(self) -> dict[str, str | int | bool | None]:
        return {
            "automatic_allowed": self.automatic_allowed,
            "safety_reasons": ",".join(r.value for r in self.reasons) or None,
            "asset_status": self.asset.status,
            "asset_id": self.asset.asset_id,
            "asset_version": self.asset.asset_version,
            "asset_tier": self.asset.criticality_tier,
            "asset_protected": self.asset.protected,
            "asset_explanation": self.asset.explanation,
            "policy_version": self.config_version,
        }


def _in_protected_network(value: str | None, config: ResponseConfig) -> bool:
    try:
        address = ipaddress.ip_address(value or "")
    except ValueError:
        return False
    return any(address in network for network in config.protected_networks)


def assess(targets: Targets, asset: AssetMatch, config: ResponseConfig) -> SafetyVerdict:
    """Every reason the system must not act on these targets by itself."""
    reasons = []
    if targets.host is None:
        reasons.append(SafetyReason.NO_TARGET)
    if asset.protected:
        reasons.append(SafetyReason.PROTECTED_ASSET)
    if any(_in_protected_network(v, config) for v in (targets.host, targets.source_ip)):
        reasons.append(SafetyReason.PROTECTED_NETWORK)
    if asset.status == "unknown":
        reasons.append(SafetyReason.ASSET_UNKNOWN)
    elif asset.status != "matched":
        reasons.append(SafetyReason.ASSET_UNCERTAIN)
    if asset.criticality_tier is not None and asset.criticality_tier not in config.automatic_tiers:
        reasons.append(SafetyReason.CRITICAL_ASSET)
    if asset.status == "matched" and asset.impact_confirmed is False:
        # Its risk may be High only because the impact is assumed.
        reasons.append(SafetyReason.IMPACT_UNCONFIRMED)
    return SafetyVerdict(asset, tuple(reasons), config.config_version)
