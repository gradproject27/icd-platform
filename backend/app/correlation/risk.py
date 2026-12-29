"""Risk of an incident (C3): a deterministic 0 to 100 score, its level and its breakdown.

The method is the one that the configuration names. risk.toml is NIST SP 800-30 (nist.py has the
tables; `_score_nist` below reads the events and the asset register). An archived configuration
without a method, such as risk-v0.3.toml, is the formula before it:

Method of the team decision of 29 Oct 2026 (docs/correlation-and-risk-design.md, section 9):

1. Each flagged event has a strength q = S * C * O * D. S is its severity (the source's own
   severity, else its kill-chain stage, else a default), C how far its dataset's label is
   trusted, O its outcome (success, failed or unknown), D a decay from the incident's clock W: the
   time of its own latest flagged event, so no other incident or event of the upload moves the
   score (risk-v0.1, P0-09). `clock = "upload"` in risk.toml gives the older upload-wide W.
2. Events are grouped by (technique, source-side entity) and each group keeps only its
   strongest event, so repeated alerts and one source scanning many targets count once.
3. L = 1 - prod(1 - q_g) over the groups (noisy-OR).
4. I = the highest FIPS 199 impact among the incident's assets; an asset with no level counts
   as the worst case and sets the flag asset_unknown.
5. score = round half up (100 * L * I), level from the OD-05 thresholds.

Only flagged events count; context events never change the score. Nothing here reads the
clock or calls the LLM (OD-04): W and evaluated_at are passed in.
"""

import os
import tomllib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Literal

from app.assets.matching import AssetIndex
from app.assets.weakness import used_weaknesses
from app.confidence.values import Confidence
from app.contracts import (
    AssetRisk,
    Event,
    EventRole,
    Incident,
    LabelStatus,
    NistAssessment,
    RiskAssessment,
    RiskContributor,
    RiskFactor,
    RiskFlag,
)
from app.correlation.config import CorrelationConfig, load_config
from app.correlation.levels import DEFAULT_RISK_CONFIG_PATH, RiskThresholds, load_thresholds
from app.correlation.nist import Impact, NistConfig, Outcome, Rated, load_nist_config, text_of

TOP_CONTRIBUTORS = 3
MAX_LISTED_ASSETS = 10
MAX_LISTED_WEAKNESSES = 10
_CLOCK_TEXT = {
    "incident": "this incident's latest flagged event",
    "upload": "the latest event of the upload",
}


@dataclass(frozen=True)
class EventConfidences:
    """risk-v1 C per flagged event (design 9A.2), computed by app.confidence before scoring.

    version names the classifier, calibrators and stacker behind the values; it is appended to
    config_version, so a score with model C never shares a version with a risk-v0 score. A
    flagged event missing from values keeps its dataset's fixed C and the incident gets the
    flag confidence_fixed (user, 26 Nov 2026).
    """

    values: Mapping[str, Confidence]
    version: str
    phase: Literal["initial", "final"] = "initial"
    versions: Mapping[str, str] = field(default_factory=dict)
    # A flag every incident scored with these values carries: llm_pending before the HPC
    # answer, llm_unavailable after it failed (design 9A.3).
    incident_flag: str | None = None


@dataclass(frozen=True)
class RiskConfig:
    config_version: str = "risk-v0.3"
    thresholds: RiskThresholds = field(default_factory=RiskThresholds)
    default_severity: float = 0.5
    stage_severity: dict[int, float] = field(default_factory=dict)
    source_severity: dict[str, float] = field(default_factory=dict)
    default_confidence: float = 1.0
    dataset_confidence: dict[str, float] = field(default_factory=dict)
    success_outcome: float = 1.0
    failed_outcome: float = 0.5
    unknown_outcome: float = 1.0
    success_values: frozenset[str] = frozenset()
    failed_values: frozenset[str] = frozenset()
    half_life: timedelta = timedelta(hours=24)
    decay_clock: Literal["incident", "upload"] = "incident"
    strong_attack_types: frozenset[str] = frozenset()
    impact_levels: dict[str, float] = field(default_factory=dict)
    unknown_impact: float = 1.0
    tier_levels: dict[int, str] = field(default_factory=dict)
    assets: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        if self.half_life <= timedelta(0):
            raise ValueError("half_life must be positive")
        if self.decay_clock not in ("incident", "upload"):
            raise ValueError("decay clock must be incident or upload")
        values = [
            self.default_severity,
            *self.stage_severity.values(),
            *self.source_severity.values(),
            self.default_confidence,
            *self.dataset_confidence.values(),
            self.success_outcome,
            self.failed_outcome,
            self.unknown_outcome,
            *self.impact_levels.values(),
            self.unknown_impact,
        ]
        if any(not 0 <= v <= 1 for v in values):
            raise ValueError("severities, confidences, outcomes and impacts must be 0 to 1")
        for tier, level in self.tier_levels.items():
            if level not in self.impact_levels:
                raise ValueError(f"tier {tier} has unknown level {level!r}")
        for pattern, level in self.assets:
            if level not in self.impact_levels:
                raise ValueError(f"asset {pattern!r} has unknown level {level!r}")


def active_risk_config_path() -> Path:
    """risk.toml, or the file ICD_RISK_CONFIG names in the same folder (a versioned archive)."""
    name = os.environ.get("ICD_RISK_CONFIG", "").strip()
    if not name:
        return DEFAULT_RISK_CONFIG_PATH
    if Path(name).name != name:
        raise ValueError("ICD_RISK_CONFIG must be a file name in app/correlation")
    return DEFAULT_RISK_CONFIG_PATH.with_name(name)


def load_risk_config(
    path: Path | None = None, assets_path: Path | None = None
) -> "RiskConfig | NistConfig":
    """Read risk.toml; assets_path adds or overrides asset levels (the fixture's, for example)."""
    path = path or active_risk_config_path()
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    if "method" in raw:
        return load_nist_config(path, assets_path)
    severity, confidence, outcome = raw["severity"], raw["confidence"], raw["outcome"]
    assets = dict(raw.get("assets", {}))
    if assets_path is not None:
        assets.update(tomllib.loads(assets_path.read_text(encoding="utf-8")))
    return RiskConfig(
        config_version=raw["config_version"],
        thresholds=load_thresholds(path),
        default_severity=severity["default"],
        stage_severity={int(k): v for k, v in severity.get("stage", {}).items()},
        source_severity={k.lower(): v for k, v in severity.get("source_values", {}).items()},
        default_confidence=confidence["default"],
        dataset_confidence=dict(confidence.get("dataset", {})),
        success_outcome=outcome["success"],
        failed_outcome=outcome["failed"],
        unknown_outcome=outcome["unknown"],
        success_values=frozenset(v.lower() for v in outcome.get("success_values", [])),
        failed_values=frozenset(v.lower() for v in outcome.get("failed_values", [])),
        half_life=timedelta(hours=raw["decay"]["half_life_hours"]),
        decay_clock=raw["decay"].get("clock", "incident"),
        strong_attack_types=frozenset(raw["decay"].get("strong_attack_types", [])),
        impact_levels=dict(raw["impact"]["levels"]),
        unknown_impact=raw["impact"]["unknown"],
        tier_levels={int(k): v for k, v in raw["impact"].get("tiers", {}).items()},
        assets=tuple(sorted(assets.items())),
    )


@dataclass(frozen=True)
class EventStrength:
    event_id: str
    technique: str
    entity: str
    severity: float
    severity_source: str
    confidence: float
    outcome: float
    outcome_known: bool
    decay: float
    confidence_source: str = "dataset"  # dataset (fixed value) or model (risk-v1 C)
    confidence_flags: tuple[str, ...] = ()

    @property
    def strength(self) -> float:
        return self.severity * self.confidence * self.outcome * self.decay


def _text(event: Event, key: str) -> str | None:
    value = event.extra_fields.get(key)
    if isinstance(value, str) and value.strip():
        return value.strip().lower()
    return None


def entity_of(event: Event) -> str:
    """Source-side entity (team, 29 Oct): src IP, else user, else host, else none."""
    if event.src_ip is not None:
        return str(event.src_ip)
    if event.user is not None and event.user.strip():
        return event.user.strip().casefold()
    if event.host is not None and event.host.strip():
        return event.host.strip().lower()
    return "none"


def _source_confidence(event: Event, config: RiskConfig | NistConfig) -> float:
    """C without a model: the rule's own confidence for a detection, else the dataset's value."""
    if event.detection is not None and event.label.status != LabelStatus.FLAGGED:
        return event.detection.confidence
    return config.dataset_confidence.get(event.provenance.dataset_id, config.default_confidence)


def event_strength(
    event: Event,
    reference: datetime,
    config: RiskConfig,
    correlation: CorrelationConfig,
    model: Confidence | None = None,
) -> EventStrength:
    attack_type = event.attack_type
    source = _text(event, "severity")
    stage = correlation.stage(attack_type)
    # The rule comes first: "severity" in an uploaded log is text that its writer chose.
    if (detection := event.detection) is not None:
        severity = config.source_severity[detection.severity.value]
        severity_source = f"{detection.severity.value}, rule {detection.rule_id}"
    elif source is not None and source in config.source_severity:
        severity, severity_source = config.source_severity[source], f"source severity {source}"
    elif stage in config.stage_severity:
        severity, severity_source = config.stage_severity[stage], f"kill-chain stage {stage}"
    else:
        severity, severity_source = config.default_severity, "default"

    action = _text(event, "action")
    if action is not None and action in config.success_values:
        outcome, known = config.success_outcome, True
    elif action is not None and action in config.failed_values:
        outcome, known = config.failed_outcome, True
    else:
        outcome, known = config.unknown_outcome, False

    if attack_type in config.strong_attack_types:
        decay = 1.0
    else:
        age = max(reference - event.timestamp, timedelta(0))
        decay = 0.5 ** (age / config.half_life)

    return EventStrength(
        event_id=event.event_id,
        technique=attack_type or "unknown",
        entity=entity_of(event),
        severity=severity,
        severity_source=severity_source,
        confidence=model.c if model is not None else _source_confidence(event, config),
        outcome=outcome,
        outcome_known=known,
        decay=decay,
        confidence_source="dataset" if model is None else "model",
        confidence_flags=() if model is None else model.flags,
    )


def asset_of(event: Event) -> str | None:
    """The affected asset: the host, else the destination IP (UNSW-NB15 flows have no host)."""
    if event.host is not None and event.host.strip():
        return event.host.strip().lower()
    if event.dst_ip is not None:
        return str(event.dst_ip)
    return None


def asset_impact(asset: str | None, config: RiskConfig) -> tuple[float, str | None]:
    """FIPS 199 impact of one asset and its level; (unknown_impact, None) when not rated."""
    if asset is not None:
        levels = [level for pattern, level in config.assets if fnmatchcase(asset, pattern)]
        if levels:
            level = max(levels, key=lambda name: (config.impact_levels[name], name))
            return config.impact_levels[level], level
    return config.unknown_impact, None


@dataclass(frozen=True)
class _Rating:
    """How one asset of the incident was rated: value 0 to 1, level (None = not rated), and why."""

    asset: str | None
    value: float
    level: str | None
    source: str = ""


def _rate(event: Event, config: RiskConfig, register: AssetIndex | None) -> _Rating:
    """The register first, by the asset that held the name at the time of the event; then the
    levels in the configuration. Only a certain match may rate an asset: an uncertain or ambiguous
    one counts as not rated (worst case), so doubt never lowers a score (P0-07)."""
    asset = asset_of(event)
    if register is not None and asset is not None:
        match = register.match(asset, None, event.timestamp)
        level = config.tier_levels.get(match.criticality_tier or 0)
        if match.status == "matched" and level is not None:
            text = f"{match.asset_id}, tier {match.criticality_tier} in the asset register, "
            return _Rating(asset, config.impact_levels[level], level, text)
        if match.status != "unknown":
            return _Rating(asset, config.unknown_impact, None, match.explanation)
    return _Rating(asset, *asset_impact(asset, config))


def matched_assets(
    incident: Incident, events: Mapping[str, Event], register: AssetIndex
) -> list[dict]:
    """Every asset of the incident's flagged events with its register match, for the record of an
    assessment. One entry per name and match, in name order."""
    found = {}
    for link in incident.events:
        if link.role == EventRole.FLAGGED:
            event = events[link.event_id]
            name = asset_of(event)
            if name is not None:
                match = register.match(name, None, event.timestamp)
                key = (name, match.status, match.asset_id or "")
                found.setdefault(key, {"name": name, **match.model_dump(mode="json")})
    return [found[key] for key in sorted(found)]


def _round_half_up(value: float) -> int:
    return int(Decimal(repr(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _fmt(value: float) -> str:
    return f"{value:.2f}"


def score_incident(
    incident: Incident,
    events: Mapping[str, Event],
    reference: datetime,
    evaluated_at: datetime,
    config: RiskConfig | NistConfig,
    correlation: CorrelationConfig,
    confidences: EventConfidences | None = None,
    register: AssetIndex | None = None,
) -> RiskAssessment:
    """Score one incident. reference is the upload's clock, used only by an archived configuration
    that says clock = "upload"; evaluated_at is only stored.

    Without confidences, how sure a detection is comes from its rule or dataset; with them, from
    the model (risk-v1)."""
    flagged = sorted(
        (events[link.event_id] for link in incident.events if link.role == EventRole.FLAGGED),
        key=lambda e: (e.timestamp, e.event_id),
    )
    if not flagged:
        # The contract already requires a flagged event; this keeps the error explicit.
        raise ValueError(f"{incident.incident_id}: no flagged event to score")
    if isinstance(config, NistConfig):
        return _score_nist(flagged, evaluated_at, config, correlation, confidences, register)
    if config.decay_clock == "incident":
        reference = flagged[-1].timestamp
    models = confidences.values if confidences is not None else {}
    strengths = [
        event_strength(e, reference, config, correlation, models.get(e.event_id)) for e in flagged
    ]

    # Strongest event per (technique, entity); ties keep the earliest event.
    groups: dict[tuple[str, str], EventStrength] = {}
    for s in strengths:
        key = (s.technique, s.entity)
        if key not in groups or s.strength > groups[key].strength:
            groups[key] = s
    ranked = sorted(groups.values(), key=lambda s: (-s.strength, s.technique, s.entity))
    remaining = 1.0
    for s in sorted(groups.values(), key=lambda s: (s.technique, s.entity)):
        remaining *= 1 - s.strength
    likelihood = 1 - remaining

    rated = [_rate(e, config, register) for e in flagged]
    unknown = [r for r in rated if r.level is None]
    impact = max(r.value for r in rated)

    raw_score = 100 * likelihood * impact
    score = _round_half_up(raw_score)

    flags: list[RiskFlag] = []
    if unknown:
        flags.append(RiskFlag.ASSET_UNKNOWN)
    if any(not s.outcome_known for s in strengths):
        flags.append(RiskFlag.OUTCOME_UNKNOWN)
    if any(s.severity_source == "default" for s in strengths):
        flags.append(RiskFlag.SEVERITY_DEFAULT)
    if confidences is not None:
        if any(s.confidence_source == "dataset" for s in strengths):
            flags.append(RiskFlag.CONFIDENCE_FIXED)
        raised = {f for s in strengths for f in s.confidence_flags}
        if confidences.incident_flag is not None:
            raised.add(confidences.incident_flag)
        for flag in (RiskFlag.NEEDS_REVIEW, RiskFlag.LLM_PENDING, RiskFlag.LLM_UNAVAILABLE):
            if flag.value in raised:
                flags.append(flag)

    top = ranked[0]
    likelihood_reason = (
        f"{len(groups)} evidence group{'s' if len(groups) != 1 else ''} from "
        f"{len(flagged)} flagged event{'s' if len(flagged) != 1 else ''}, combined by noisy-OR; "
        f"strongest: {top.technique} from {top.entity} ({_fmt(top.strength)}); "
        f"age measured from {reference.strftime('%Y-%m-%d %H:%M:%S')} UTC, "
        f"{_CLOCK_TEXT[config.decay_clock]}"
    )
    if unknown:
        names = sorted({r.source or r.asset or "none" for r in unknown})
        impact_reason = (
            f"asset not rated ({', '.join(names)}): "
            f"assumed {_fmt(config.unknown_impact)} (CVSS v4.0: Not Defined = High, worst case)"
        )
    else:
        top_asset = max(rated, key=lambda r: (r.value, r.asset or ""))
        impact_reason = (
            f"highest asset {top_asset.asset}: {top_asset.source}"
            f"FIPS 199 {top_asset.level} ({_fmt(top_asset.value)})"
        )

    return RiskAssessment(
        score=score,
        level=config.thresholds.level_for(score),
        factors=[
            RiskFactor(
                name="likelihood",
                value=likelihood,
                weight=1.0,
                contribution=100 * likelihood,
                reason=likelihood_reason,
            ),
            RiskFactor(
                name="impact",
                value=impact,
                weight=1.0,
                contribution=raw_score - 100 * likelihood,
                reason=impact_reason,
            ),
        ],
        config_version=config.config_version
        if confidences is None
        else f"{config.config_version}+{confidences.version}",
        computed_at=evaluated_at,
        phase=None if confidences is None else confidences.phase,
        confidence_versions={} if confidences is None else dict(confidences.versions),
        likelihood=likelihood,
        impact=impact,
        flags=flags,
        top_contributors=[
            RiskContributor(
                technique=s.technique,
                entity=s.entity,
                strength=s.strength,
                event_id=s.event_id,
                reason=(
                    f"severity {_fmt(s.severity)} ({s.severity_source}) x confidence "
                    f"{_fmt(s.confidence)}{_confidence_note(s.event_id, models)} x outcome "
                    f"{_fmt(s.outcome)}{'' if s.outcome_known else ' (unknown)'} "
                    f"x decay {_fmt(s.decay)}"
                ),
            )
            for s in ranked[:TOP_CONTRIBUTORS]
        ],
    )


# ---- NIST SP 800-30 --------------------------------------------------------------------------


@dataclass(frozen=True)
class _Judged:
    """One flagged event, rated on the asset it attacked."""

    event: Event
    asset: str | None
    asset_id: str | None
    stage: str
    outcome: Outcome
    proof: str | None  # the rule that confirms the attack worked
    confidence: float
    basis: str
    impact_text: str
    rated: Rated
    weaknesses: list[str]

    @property
    def order(self) -> tuple:
        return (*self.rated.order, self.confidence)


def _outcome(event: Event, config: NistConfig) -> tuple[Outcome, str | None]:
    status = event.extra_fields.get("status")
    broke = isinstance(status, int) and status >= config.server_error
    if _text(event, "action") in config.failed_values and not broke:
        return "blocked", None
    hits = sorted({d.rule_id for d in event.detections} & config.proof_rules)
    return ("confirmed", hits[0]) if hits else ("unknown", None)


def _impact(
    event: Event, config: NistConfig, register: AssetIndex | None
) -> tuple[str | None, Impact, str, str]:
    """(register ID, rating, basis, why). A rating counts only when the asset is certain and the
    Risk Owner has confirmed one; anything else is the assumed level, so doubt never lowers it."""
    name = asset_of(event)
    assumed = Impact.same(config.assumed_impact)
    if name is None:
        return None, assumed, "assumed", "the events name no asset"
    if register is not None:
        match = register.match(name, None, event.timestamp)
        if match.status == "matched":
            asset = register.by_id[match.asset_id]
            if asset.confirmation is None or asset.profile is None:
                return asset.asset_id, assumed, "assumed", (
                    f"the Risk Owner has not confirmed a rating of {asset.asset_id}"
                )  # fmt: skip
            r = asset.confirmation.rating
            rating = Impact(r.confidentiality, r.integrity, r.availability)
            if asset.rating_status == "confirmed":
                return asset.asset_id, rating, "confirmed", "confirmed by the Risk Owner"
            return asset.asset_id, rating, "last_confirmed", (
                "last confirmed by the Risk Owner; a newer rating waits for confirmation"
            )  # fmt: skip
        if match.status != "unknown":
            return None, assumed, "assumed", match.explanation
    if (configured := config.configured_impact(name)) is not None:
        return None, configured, "configured", "set in the configuration of this run"
    return None, assumed, "assumed", f"{name} is not in the asset register"


def _asset_risk(
    j: _Judged, corroborated: bool, stages: int, success_seen: bool, config: NistConfig
) -> AssetRisk:
    r, event = j.rated, j.event
    only_available = event.attack_type in config.availability_only
    missing = []
    if j.basis == "assumed" and j.asset_id is None:
        missing.append(RiskFlag.ASSET_UNKNOWN)
    elif j.basis in ("assumed", "last_confirmed"):
        missing.append(RiskFlag.IMPACT_UNCONFIRMED)
    if j.outcome == "unknown":
        missing.append(RiskFlag.OUTCOME_UNKNOWN)
    if j.stage == "unknown":
        missing.append(RiskFlag.ATTACK_TYPE_UNKNOWN)
    raised = f", one level more because {stages} attack stages were seen" if corroborated else ""
    result = {
        "blocked": "the attempt was blocked or failed",
        "unknown": "the logs do not show whether it worked",
        "confirmed": f"success is confirmed by rule {j.proof}",
    }[j.outcome]
    if j.weaknesses and r.harm != config.harm_of(j.stage, j.outcome):
        names = " and ".join(j.weaknesses[:2])
        result += f", one level more because the verified weakness {names} was open"
    stage = "stage not known" if j.stage == "unknown" else f"stage {j.stage.replace('_', ' ')}"
    part = "availability only, " if only_available else ""
    assumed = "assumed: " if j.basis == "assumed" else ""
    return AssetRisk(
        asset=j.asset,
        asset_id=j.asset_id,
        event_id=event.event_id,
        attack_type=event.attack_type,
        stage=j.stage,
        stride=list(config.stride.get(event.attack_type or "", ())),
        outcome=j.outcome,
        certainty=r.certainty,
        harm=r.harm,
        likelihood=r.likelihood,
        impact=r.impact,
        impact_part="availability" if only_available else "highest",
        impact_basis=j.basis,
        risk=r.risk,
        reasons=[
            f"Certainty {text_of(r.certainty)}: detection confidence {_fmt(j.confidence)}{raised}",
            f"Harm {text_of(r.harm)}: {stage}, {result}",
            f"Likelihood {text_of(r.likelihood)}: certainty and harm (NIST Table G-5)",
            f"Impact {text_of(r.impact)}: {part}{assumed}{j.impact_text}",
            f"Risk {text_of(r.risk)}: likelihood and impact (NIST Table I-2)",
        ],
        missing=missing,
        weaknesses=j.weaknesses[:MAX_LISTED_WEAKNESSES],
        success_seen=success_seen,
    )


def _score_nist(
    flagged: list[Event],
    evaluated_at: datetime,
    config: NistConfig,
    correlation: CorrelationConfig,
    confidences: EventConfidences | None,
    register: AssetIndex | None,
) -> RiskAssessment:
    models = confidences.values if confidences is not None else {}

    def stage_of(event: Event) -> str:
        grouped_as = correlation.stage_names.get(correlation.stage(event.attack_type))
        return config.stage_of(event.attack_type, grouped_as)

    stages = len({stage_of(e) for e in flagged} - {"unknown"})
    corroborated = stages >= config.corroboration_stages
    best: dict[str, _Judged] = {}  # the deciding event of each asset; ties keep the earliest
    groups: dict[tuple[str, str], _Judged] = {}
    broken: set[str] = set()  # assets with a confirmed success
    for event in flagged:
        model = models.get(event.event_id)
        confidence = model.c if model is not None else _source_confidence(event, config)
        outcome, proof = _outcome(event, config)
        asset_id, impact, basis, why = _impact(event, config, register)
        level = (
            impact.availability if event.attack_type in config.availability_only else impact.highest
        )
        stage = stage_of(event)
        weak = []
        if register is not None and asset_id is not None:
            weak = used_weaknesses(event, register.weaknesses.get(asset_id, ()))
        rated = config.rate(
            config.certainty_of(confidence, corroborated=corroborated), stage, outcome, level,
            weakness=bool(weak),
        )  # fmt: skip
        name = asset_of(event)
        judged = _Judged(
            event, name, asset_id, stage, outcome, proof, confidence, basis, why, rated, weak
        )
        home = asset_id or f"name:{name}"
        if outcome == "confirmed":
            broken.add(home)
        for table, key in (
            (best, home),
            (groups, (event.attack_type or "unknown", entity_of(event))),
        ):
            if key not in table or judged.order > table[key].order:
                table[key] = judged

    ordered = sorted(best)
    ordered.sort(key=lambda k: best[k].order, reverse=True)  # stable: equal ones in name order
    assets = [_asset_risk(best[k], corroborated, stages, k in broken, config) for k in ordered]
    top = assets[0]
    score = config.scores[top.risk]
    likelihood, impact = config.value(top.likelihood), config.value(top.impact)

    missing = {flag for a in assets for flag in a.missing}
    if confidences is not None:
        if any(e.event_id not in models for e in flagged):
            missing.add(RiskFlag.CONFIDENCE_FIXED)
        raised = {f for e in flagged if (m := models.get(e.event_id)) for f in m.flags}
        raised.add(confidences.incident_flag)
        missing |= {
            flag
            for flag in (RiskFlag.NEEDS_REVIEW, RiskFlag.LLM_PENDING, RiskFlag.LLM_UNAVAILABLE)
            if flag.value in raised
        }

    ranked = sorted(groups)
    ranked.sort(key=lambda k: groups[k].order, reverse=True)
    where = f" on {top.asset_id or top.asset}" if top.asset else ""
    certainty, harm, _, impact_reason, risk_reason = top.reasons
    return RiskAssessment(
        score=score,
        level=config.thresholds.level_for(score),
        factors=[
            RiskFactor(
                name="likelihood",
                value=likelihood,
                weight=1.0,
                contribution=100 * likelihood,
                reason=f"Likelihood {text_of(top.likelihood)}{where}. {certainty}. {harm}",
            ),
            RiskFactor(
                name="impact",
                value=impact,
                weight=1.0,
                contribution=score - 100 * likelihood,
                reason=f"{impact_reason}. {risk_reason}",
            ),
        ],
        config_version=config.config_version
        if confidences is None
        else f"{config.config_version}+{confidences.version}",
        computed_at=evaluated_at,
        phase=None if confidences is None else confidences.phase,
        confidence_versions={} if confidences is None else dict(confidences.versions),
        likelihood=likelihood,
        impact=impact,
        flags=[flag for flag in RiskFlag if flag in missing],
        top_contributors=[
            RiskContributor(
                technique=technique,
                entity=entity,
                strength=config.value(j.rated.likelihood),
                event_id=j.event.event_id,
                reason=(
                    f"certainty {text_of(j.rated.certainty)} (confidence {_fmt(j.confidence)}"
                    f"{_confidence_note(j.event.event_id, models)}), harm {text_of(j.rated.harm)} "
                    f"({'result not known' if j.outcome == 'unknown' else j.outcome})"
                    f"{f', rule {d.rule_id}' if (d := j.event.detection) else ''}"
                ),
            )
            for technique, entity in ranked[:TOP_CONTRIBUTORS]
            for j in (groups[technique, entity],)
        ],
        nist=NistAssessment(assets=assets[:MAX_LISTED_ASSETS], assets_rated=len(assets)),
    )


def _confidence_note(event_id: str, models: Mapping[str, Confidence]) -> str:
    """The inputs behind a model C (design 9A.3: p_clf, p_llm and C of the strongest event)."""
    model = models.get(event_id)
    if model is None:
        return " (dataset value)" if models else ""
    parts = [f"p_clf {_fmt(model.p_clf)}" if model.p_clf is not None else "no p_clf"]
    parts.append(f"p_llm {_fmt(model.p_llm)}" if model.p_llm is not None else "no p_llm")
    return f" ({', '.join(parts)})"


def dataset_clock(events: Iterable[Event]) -> datetime:
    """The latest event time in the input: W when the decay clock is the upload's."""
    return max(e.timestamp for e in events)


def score_incidents(
    incidents: Iterable[Incident],
    events: Iterable[Event],
    evaluated_at: datetime,
    config: RiskConfig | NistConfig | None = None,
    correlation: CorrelationConfig | None = None,
    reference: datetime | None = None,
    confidences: EventConfidences | None = None,
    register: AssetIndex | None = None,
) -> tuple[Incident, ...]:
    """Score every incident of a batch.

    Each incident is scored against its own clock, so scores do not depend on the batch.
    reference is used only with clock = "upload" (risk.toml): the latest time in events, unless
    it is given because events holds only part of the batch.
    """
    config = config or load_risk_config()
    correlation = correlation or load_config()
    by_id = {e.event_id: e for e in events}
    incidents = tuple(incidents)
    if not incidents:
        return ()
    if reference is None:
        reference = dataset_clock(by_id.values())
    scored = []
    for incident in incidents:
        flagged = [link for link in incident.events if link.role == EventRole.FLAGGED]
        if any(not by_id[link.event_id].suspicious for link in flagged):
            raise ValueError(
                f"{incident.incident_id}: a flagged link points to a non-flagged event"
            )
        risk = score_incident(
            incident, by_id, reference, evaluated_at, config, correlation, confidences, register
        )
        # Re-validated, so a scored incident is checked by the contract like any other.
        scored.append(Incident.model_validate({**incident.model_dump(), "risk": risk.model_dump()}))
    return tuple(scored)
