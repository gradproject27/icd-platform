"""Incident risk by NIST SP 800-30 Rev. 1 (risk update, step 3). Values and tables: risk.toml.

For each attacked asset: certainty x harm gives the likelihood (Table G-5), and likelihood x impact
gives the risk (Table I-2). The event with the highest risk decides an asset, and the asset with the
highest risk decides the incident. This module knows levels only; risk.py reads the events and the
asset register. Nothing here reads a clock or calls the LLM (OD-04).
"""

import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Literal

from app.contracts import Level
from app.correlation.levels import RiskThresholds, load_thresholds

LEVELS = tuple(Level)  # lowest first
METHOD = "nist-sp-800-30"
OUTCOMES = ("blocked", "unknown", "confirmed")
STRIDE = (
    "Spoofing",
    "Tampering",
    "Repudiation",
    "Information disclosure",
    "Denial of service",
    "Elevation of privilege",
)
Outcome = Literal["blocked", "unknown", "confirmed"]
Row = tuple[Level, ...]


def rank(level: Level) -> int:
    return LEVELS.index(level)


def text_of(level: Level) -> str:
    return level.value.replace("_", " ")


def _rises(row: Row) -> bool:
    return [rank(v) for v in row] == sorted(rank(v) for v in row)


@dataclass(frozen=True)
class Impact:
    """The rating of one asset, and what it rests on."""

    confidentiality: Level
    integrity: Level
    availability: Level

    @classmethod
    def same(cls, level: Level) -> "Impact":
        return cls(level, level, level)

    @property
    def highest(self) -> Level:
        return max((self.confidentiality, self.integrity, self.availability), key=rank)


@dataclass(frozen=True)
class Rated:
    certainty: Level
    harm: Level
    likelihood: Level
    impact: Level
    risk: Level

    @property
    def order(self) -> tuple[int, ...]:
        """Higher first; incidents and assets of the same risk are sorted by impact, then harm."""
        return tuple(
            rank(v) for v in (self.risk, self.impact, self.harm, self.likelihood, self.certainty)
        )


@dataclass(frozen=True)
class NistConfig:
    config_version: str
    scores: Mapping[Level, int]
    certainty: tuple[tuple[Level, float], ...]  # highest level first
    harm: Mapping[str, Row]  # stage -> blocked, unknown, confirmed
    likelihood: Mapping[Level, Row]
    risk: Mapping[Level, Row]
    proof_rules: frozenset[str]
    failed_values: frozenset[str]
    server_error: int = 500
    thresholds: RiskThresholds = field(default_factory=RiskThresholds)
    default_confidence: float = 1.0
    dataset_confidence: Mapping[str, float] = field(default_factory=dict)
    corroboration_stages: int = 2
    weakness_levels: int = 1  # a verified weakness that the attack uses adds this much harm
    stages: Mapping[str, str] = field(default_factory=dict)
    assumed_impact: Level = Level.HIGH
    availability_only: frozenset[str] = frozenset()
    assets: tuple[tuple[str, Level], ...] = ()
    stride: Mapping[str, tuple[str, ...]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """A mistake in the file must stop ICD, not change a risk quietly."""
        scores = [self.scores.get(level) for level in LEVELS]
        if (
            None in scores
            or scores != sorted(set(scores))
            or not 0 <= scores[0] < scores[-1] <= 100
        ):
            raise ValueError("scores must rise from very_low to very_high, within 0 to 100")
        if [lv for lv, _ in self.certainty] != list(LEVELS[:0:-1]):
            raise ValueError("certainty needs a limit for every level above very_low")
        limits = [limit for _, limit in self.certainty]
        if limits != sorted(set(limits), reverse=True) or not 0 < limits[-1] <= limits[0] <= 1:
            raise ValueError("the certainty limits must fall from very_high to low, within 0 to 1")
        trust = (self.default_confidence, *self.dataset_confidence.values())
        if any(not 0 <= v <= 1 for v in trust):
            raise ValueError("confidences must be 0 to 1")
        if self.corroboration_stages < 2:
            raise ValueError("corroboration needs at least two stages")
        if self.weakness_levels not in (0, 1):
            raise ValueError("a weakness adds no level or one")
        for name, table in (("likelihood", self.likelihood), ("risk", self.risk)):
            rows = [table.get(level, ()) for level in LEVELS]
            if any(len(row) != len(LEVELS) for row in rows):
                raise ValueError(f"the {name} table must have five rows of five levels")
            if not all(_rises(line) for line in (*rows, *zip(*rows, strict=True))):
                raise ValueError(f"the {name} table must never fall along a row or a column")
        if "unknown" not in self.harm:
            raise ValueError("harm needs a row for an unknown stage")
        for stage, row in self.harm.items():
            if len(row) != len(OUTCOMES) or not _rises(row):
                raise ValueError(f"harm {stage}: needs three levels that never fall")
        if missing := set(self.stages.values()) - set(self.harm):
            raise ValueError(f"no harm row for stage {sorted(missing)[0]!r}")
        for attack_type, classes in self.stride.items():
            if unknown := set(classes) - set(STRIDE):
                raise ValueError(f"{attack_type}: unknown STRIDE class {sorted(unknown)[0]!r}")

    def stage_of(self, attack_type: str | None, grouped_as: str | None) -> str:
        """`grouped_as` is the stage name that the correlation uses."""
        stage = self.stages.get(attack_type or "", grouped_as)
        return stage if stage in self.harm else "unknown"

    def certainty_of(self, confidence: float, *, corroborated: bool) -> Level:
        level = next((lv for lv, limit in self.certainty if confidence >= limit), Level.VERY_LOW)
        return LEVELS[min(rank(level) + corroborated, len(LEVELS) - 1)]

    def harm_of(self, stage: str, outcome: Outcome, *, weakness: bool = False) -> Level:
        """A blocked attempt did not get to use the weakness."""
        level = rank(self.harm[stage][OUTCOMES.index(outcome)])
        if weakness and outcome != "blocked":
            level += self.weakness_levels
        return LEVELS[min(level, len(LEVELS) - 1)]

    def rate(
        self,
        certainty: Level,
        stage: str,
        outcome: Outcome,
        impact: Level,
        *,
        weakness: bool = False,
    ) -> Rated:
        harm = self.harm_of(stage, outcome, weakness=weakness)
        likelihood = self.likelihood[certainty][rank(harm)]
        return Rated(certainty, harm, likelihood, impact, self.risk[likelihood][rank(impact)])

    def contained(self, now: Rated, *, success_seen: bool) -> Rated:
        """The rating once the asset is isolated: harm is Low at most. The harm that a confirmed
        success did stays, so then the risk falls by one level at most (NR-13)."""
        harm = min(now.harm, Level.LOW, key=rank)
        likelihood = self.likelihood[now.certainty][rank(harm)]
        risk = self.risk[likelihood][rank(now.impact)]
        if success_seen:
            risk = LEVELS[max(rank(risk), rank(now.risk) - 1)]
        return Rated(now.certainty, harm, likelihood, now.impact, risk)

    def value(self, level: Level) -> float:
        """A level as NIST's semi-quantitative value, 0 to 1."""
        return self.scores[level] / 100

    def configured_impact(self, asset: str) -> Impact | None:
        found = [level for pattern, level in self.assets if fnmatchcase(asset, pattern)]
        return Impact.same(max(found, key=rank)) if found else None


def _row(values: list[str]) -> Row:
    return tuple(Level(v) for v in values)


def load_nist_config(path: Path, assets_path: Path | None = None) -> NistConfig:
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    if raw.get("method") != METHOD:
        raise ValueError(f"{path.name}: method must be {METHOD!r}")
    assets = dict(raw.get("assets", {}))
    if assets_path is not None:
        assets.update(tomllib.loads(assets_path.read_text(encoding="utf-8")))
    return NistConfig(
        config_version=raw["config_version"],
        thresholds=load_thresholds(path),
        scores={Level(k): v for k, v in raw["scores"].items()},
        certainty=tuple((lv, raw["certainty"][lv.value]) for lv in LEVELS[:0:-1]),
        default_confidence=raw["confidence"]["default"],
        dataset_confidence=dict(raw["confidence"].get("dataset", {})),
        corroboration_stages=raw["corroboration"]["stages"],
        weakness_levels=raw["weakness"]["levels"],
        harm={stage: _row(row) for stage, row in raw["harm"].items()},
        stages=dict(raw.get("stages", {})),
        proof_rules=frozenset(raw["proof"]["rules"]),
        failed_values=frozenset(v.lower() for v in raw["proof"]["blocked_values"]),
        server_error=raw["proof"]["server_error"],
        likelihood={Level(k): _row(row) for k, row in raw["likelihood"].items()},
        risk={Level(k): _row(row) for k, row in raw["risk"].items()},
        assumed_impact=Level(raw["impact"]["assumed"]),
        availability_only=frozenset(raw["impact"]["availability_only"]),
        assets=tuple(sorted((k, Level(v)) for k, v in assets.items())),
        stride={k: tuple(v) for k, v in raw.get("stride", {}).items()},
    )
