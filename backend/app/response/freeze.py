"""Freeze preconditions (FR-43, NFR-SF-06, OD-16, OD-17; response spec section 5).

An incident freezes only when every precondition holds. The check returns every failing reason,
so the audit record and the tests can say exactly why an incident did not freeze.
"""

from dataclasses import dataclass
from enum import StrEnum

from app.assets.schemas import normalize_hostname
from app.contracts import AnalysisStatus, AssetRisk, Incident, Level
from app.correlation import is_high
from app.response.config import ResponseConfig, Rule
from app.response.targets import Targets


class NoFreezeReason(StrEnum):
    ANALYSIS_NOT_VALID = "analysis_not_valid"  # precondition 1 (OD-09)
    RISK_NOT_HIGH = "risk_not_high"  # precondition 2 (OD-05); also when not scored yet
    ATTACK_NOT_CLEAR = "attack_not_clear"  # precondition 2 under the rule "attack" (NR-18)
    CONFIDENCE_BELOW_THRESHOLD = "confidence_below_threshold"  # precondition 3 (OD-16)
    WINDOW_ALREADY_OPEN = "window_already_open"  # precondition 4 (OD-17)
    NO_TARGET_HOST = "no_target_host"  # decision D3: a freeze must isolate a host


@dataclass(frozen=True)
class FreezeCheck:
    reasons: tuple[NoFreezeReason, ...]

    @property
    def freeze(self) -> bool:
        return not self.reasons

    def as_details(self) -> dict[str, str | bool]:
        return {"freeze": self.freeze, "reasons": ",".join(r.value for r in self.reasons)}


def report_valid(incident: Incident) -> bool:
    """Decision D2: a valid analysis is a succeeded analysis with a stored report.

    The Incident contract sets confidence exactly when the analysis succeeded, so a failed or
    missing analysis never has a confidence and can never pass precondition 3 either.
    """
    return (
        incident.analysis_status == AnalysisStatus.SUCCEEDED
        and incident.latest_report_id is not None
    )


def rated_target(
    incident: Incident, host: str | None, asset_id: str | None = None
) -> AssetRisk | None:
    """The rating of the host that a response would isolate, not of another attacked asset."""
    if incident.risk is None or incident.risk.nist is None or host is None:
        return None
    name = normalize_hostname(host)
    for asset in incident.risk.nist.assets:
        same = asset.asset is not None and normalize_hostname(asset.asset) == name
        if same or (asset_id is not None and asset.asset_id == asset_id):
            return asset
    return None


CLEAR = (Level.HIGH, Level.VERY_HIGH)


def attack_is_clear(incident: Incident, host: str | None, asset_id: str | None = None) -> bool:
    """Certainty and harm are both High or above on the target itself. The impact has no part."""
    target = rated_target(incident, host, asset_id)
    return target is not None and target.certainty in CLEAR and target.harm in CLEAR


def check_freeze(
    incident: Incident,
    targets: Targets,
    *,
    window_open: bool,
    config: ResponseConfig,
    asset_id: str | None = None,
) -> FreezeCheck:
    """Every precondition that fails; none means the incident freezes."""
    reasons = []
    if not report_valid(incident):
        reasons.append(NoFreezeReason.ANALYSIS_NOT_VALID)
    if not is_high(incident.risk):
        if config.rule == Rule.RISK_HIGH:
            reasons.append(NoFreezeReason.RISK_NOT_HIGH)
        elif not attack_is_clear(incident, targets.host, asset_id):
            reasons.append(NoFreezeReason.ATTACK_NOT_CLEAR)
    if incident.confidence is None or incident.confidence < config.confidence_threshold:
        reasons.append(NoFreezeReason.CONFIDENCE_BELOW_THRESHOLD)
    if window_open:
        reasons.append(NoFreezeReason.WINDOW_ALREADY_OPEN)
    if targets.host is None:
        reasons.append(NoFreezeReason.NO_TARGET_HOST)
    return FreezeCheck(tuple(reasons))
