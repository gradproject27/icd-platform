"""Which entity fields a source can supply, for evidence completeness (P0-01).

The profile is declared per dataset in evidence_profiles.toml, never guessed from the events: if
absence itself excused a field, thin evidence would always look complete.
"""

import tomllib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

PROFILES_PATH = Path(__file__).with_name("evidence_profiles.toml")
ENTITY_FIELDS = ("host", "src_ip", "dst_ip", "user")


@dataclass(frozen=True)
class EvidenceProfile:
    kind: str
    required: tuple[str, ...]
    config_version: str

    def __post_init__(self) -> None:
        if not self.required or not set(self.required) <= set(ENTITY_FIELDS):
            raise ValueError(f"{self.kind}: required must be a non-empty part of {ENTITY_FIELDS}")
        if len(set(self.required)) != len(self.required):
            raise ValueError(f"{self.kind}: a required field is listed twice")

    @property
    def not_recorded(self) -> tuple[str, ...]:
        """Key fields the source never records: a limit of the source, shown to the analyst."""
        return tuple(name for name in DEFAULT_REQUIRED if name not in self.required)


DEFAULT_REQUIRED = ("host", "src_ip", "user")
DEFAULT_PROFILE = EvidenceProfile("host_log", DEFAULT_REQUIRED, "evidence-v1")


@lru_cache(maxsize=4)
def load_profiles(path: Path = PROFILES_PATH) -> tuple[EvidenceProfile, dict[str, EvidenceProfile]]:
    """(default profile, profile per dataset_id)."""
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    version = raw["config_version"]

    def profile(entry: dict) -> EvidenceProfile:
        return EvidenceProfile(entry["kind"], tuple(entry["required"]), version)

    return profile(raw["default"]), {k: profile(v) for k, v in raw["sources"].items()}


def profile_for(dataset_id: str | None) -> EvidenceProfile:
    default, sources = load_profiles()
    return sources.get(dataset_id or "", default)
