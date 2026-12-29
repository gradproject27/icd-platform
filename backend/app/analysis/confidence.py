"""Analysis confidence (OD-16), computed by the analysis component, never by the model.

confidence = grounding_rate * (GROUNDING_FLOOR + (1 - GROUNDING_FLOOR) * completeness)

- grounding_rate: share of factual claims whose cited events carry every entity they name.
- completeness: share of the entity fields the source can supply (evidence_profile.py) that are
  present on the flagged events. For a host log these are host, src_ip and user; for a network
  flow, src_ip and dst_ip (P0-01).

With every claim grounded, full key fields give 1.0 and no key fields give 0.6, so thin evidence
alone never reaches the 0.75 freeze gate. An insufficient_evidence output gets 0.0. The value is a
score from 0 to 1, not a calibrated probability. It says how well the report rests on the
evidence. It is not the detection confidence of the source and not the business risk; those are
kept apart (RiskAssessment). GROUNDING_FLOOR is a proposal (AI1, Week 1).
"""

from dataclasses import asdict, dataclass

from app.analysis.evidence_profile import DEFAULT_PROFILE, EvidenceProfile
from app.analysis.grounding import GroundingResult
from app.analysis.output import AnalysisOutcome, LlmOutput
from app.contracts import EventRole, EvidencePackage

GROUNDING_FLOOR = 0.6
KEY_FIELDS = DEFAULT_PROFILE.required


@dataclass(frozen=True)
class ConfidenceBasis:
    """Everything the number was made from, stored with the report so it can be explained."""

    confidence: float
    grounding_rate: float
    completeness: float
    insufficient_evidence: bool
    source_kind: str
    required_fields: tuple[str, ...]
    missing: dict[str, int]  # required field -> judged events without it
    not_recorded_by_source: tuple[str, ...]
    judged_events: int
    evidence_config_version: str

    def as_json(self) -> dict:
        data = asdict(self)
        data["required_fields"] = list(self.required_fields)
        data["not_recorded_by_source"] = list(self.not_recorded_by_source)
        return data


def _judged(evidence: EvidencePackage) -> list:
    """The flagged events (all events if none is flagged)."""
    return [e for e in evidence.events if e.role == EventRole.FLAGGED] or list(evidence.events)


def _missing(evidence: EvidencePackage, profile: EvidenceProfile) -> dict[str, int]:
    events = _judged(evidence)
    return {name: sum(getattr(e, name) is None for e in events) for name in profile.required}


def evidence_completeness(
    evidence: EvidencePackage, profile: EvidenceProfile = DEFAULT_PROFILE
) -> float:
    """Share of the source's entity fields present on the judged events; 0 with no events."""
    events = _judged(evidence)
    if not events:
        return 0.0
    total = len(events) * len(profile.required)
    return (total - sum(_missing(evidence, profile).values())) / total


def confidence_basis(
    output: LlmOutput,
    grounding: GroundingResult,
    evidence: EvidencePackage,
    profile: EvidenceProfile = DEFAULT_PROFILE,
) -> ConfidenceBasis | None:
    """The confidence and its inputs; None when the analysis is not valid (FR-42)."""
    if not grounding.valid:
        return None
    completeness = evidence_completeness(evidence, profile)
    insufficient = output.analysis_status == AnalysisOutcome.INSUFFICIENT_EVIDENCE
    value = grounding.grounding_rate * (GROUNDING_FLOOR + (1 - GROUNDING_FLOOR) * completeness)
    return ConfidenceBasis(
        confidence=0.0 if insufficient else round(value, 4),
        grounding_rate=grounding.grounding_rate,
        completeness=completeness,
        insufficient_evidence=insufficient,
        source_kind=profile.kind,
        required_fields=profile.required,
        missing={k: n for k, n in _missing(evidence, profile).items() if n},
        not_recorded_by_source=profile.not_recorded,
        judged_events=len(_judged(evidence)),
        evidence_config_version=profile.config_version,
    )


def compute_confidence(
    output: LlmOutput,
    grounding: GroundingResult,
    evidence: EvidencePackage,
    profile: EvidenceProfile = DEFAULT_PROFILE,
) -> float | None:
    """Confidence for a valid analysis; None when the analysis is not valid (FR-42)."""
    basis = confidence_basis(output, grounding, evidence, profile)
    return None if basis is None else basis.confidence
