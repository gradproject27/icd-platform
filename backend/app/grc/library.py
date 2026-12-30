"""Reads library.toml: standards with short clause titles, ICD's own controls, proposed mappings."""

import tomllib
from dataclasses import dataclass
from functools import cache
from pathlib import Path

LIBRARY_PATH = Path(__file__).with_name("library.toml")
RELATIONS = ("equivalent", "overlapping", "partial", "conflicting")


@dataclass(frozen=True)
class Standard:
    key: str
    title: str
    about: str
    kind: str
    url: str
    clauses: dict[str, str]


@dataclass(frozen=True)
class Control:
    key: str
    title: str
    clauses: tuple[str, ...]
    attacks: tuple[str, ...]
    policy: str
    standard: tuple[str, ...]
    procedure: tuple[str, ...]


@dataclass(frozen=True)
class Proposal:
    source: str
    target: str
    relation: str
    reason: str
    difference: str


@dataclass(frozen=True)
class Library:
    version: str
    standards: dict[str, Standard]
    controls: dict[str, Control]
    mappings: tuple[Proposal, ...]

    def title_of(self, ref: str) -> str | None:
        """ "pci:6.3.3" -> its short title; null for a clause that the library does not have."""
        key, _, clause = ref.partition(":")
        standard = self.standards.get(key)
        return standard.clauses.get(clause) if standard else None

    def __post_init__(self) -> None:
        for control in self.controls.values():
            for ref in control.clauses:
                if self.title_of(ref) is None:
                    raise ValueError(f"control {control.key}: unknown clause {ref}")
        seen = set()
        for one in self.mappings:
            pair = frozenset((one.source, one.target))
            if pair in seen or len(pair) != 2:
                raise ValueError(f"the mapping {one.source} to {one.target} is there twice")
            seen.add(pair)
            if one.source.split(":")[0] == one.target.split(":")[0]:
                raise ValueError(f"{one.source} and {one.target} are of the same standard")
            if None in (self.title_of(one.source), self.title_of(one.target)):
                raise ValueError(f"unknown clause in {one.source} to {one.target}")
            if one.relation not in RELATIONS or not one.reason:
                raise ValueError(f"{one.source} to {one.target} needs a relation and a reason")
            if (one.relation == "equivalent") == bool(one.difference):
                raise ValueError(f"{one.source} to {one.target}: say the difference, or equivalent")


@cache
def load_library(path: Path = LIBRARY_PATH) -> Library:
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    lists = ("clauses", "attacks", "standard", "procedure")
    return Library(
        version=raw["version"],
        standards={s["key"]: Standard(**s) for s in raw["standards"]},
        controls={
            c["key"]: Control(**{k: tuple(v) if k in lists else v for k, v in c.items()})
            for c in raw["controls"]
        },
        mappings=tuple(Proposal(**m) for m in raw["mappings"]),
    )
