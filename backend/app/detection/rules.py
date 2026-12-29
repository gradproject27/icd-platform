"""The detection rules (rules.toml): their format, checks and version."""

import hashlib
import re
import tomllib
from collections.abc import Callable
from functools import cache, cached_property
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.contracts import Detection, Event, Severity
from app.contracts.common import Id, JsonScalar

RULES_PATH = Path(__file__).with_name("rules.toml")
# What a regular expression reads of one value: a whole log line (lines.MAX_LINE_BYTES). With less,
# an attacker hides behind filler. A pattern must stay fast on such a value (test_rules.py).
MAX_TEXT = 64 * 1024
Text = Annotated[str, StringConstraints(min_length=1)]
_EVENT_FIELDS = frozenset(
    {"event_type", "host", "src_ip", "dst_ip", "src_port", "dst_port", "protocol", "user"}
)


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


def _check_field(name: str) -> None:
    if name not in _EVENT_FIELDS and not name.startswith("extra."):
        raise ValueError(f"unknown field {name!r}")


def field_value(event: Event, name: str) -> JsonScalar:
    """An Event field, or with `extra.` one of the source's own fields; null when absent."""
    if name.startswith("extra."):
        return event.extra_fields.get(name.removeprefix("extra."))
    value = getattr(event, name)
    return value if value is None or isinstance(value, int) else str(value)


class Condition(_Model):
    """`is`: one of the values, ignoring case. `regex`: any of the patterns is found, ignoring
    case. `between`: a number from the first value to the second. A missing field never matches."""

    field: Text
    op: Literal["is", "regex", "between"]
    value: list[JsonScalar] = Field(min_length=1)

    @model_validator(mode="after")
    def _check(self) -> Self:
        _check_field(self.field)
        if self.op == "regex":
            for pattern in self.value:
                re.compile(str(pattern))
        if self.op == "between" and (
            len(self.value) != 2 or not all(isinstance(v, int | float) for v in self.value)
        ):
            raise ValueError("between needs two numbers")
        return self

    @cached_property
    def _test(self) -> Callable[[JsonScalar], bool]:
        if self.op == "is":
            wanted = {str(v).casefold() for v in self.value}
            return lambda value: str(value).strip().casefold() in wanted
        if self.op == "regex":
            patterns = [re.compile(str(p), re.IGNORECASE) for p in self.value]
            return lambda value: any(p.search(str(value)[:MAX_TEXT]) for p in patterns)
        low, high = self.value
        return lambda value: isinstance(value, int | float) and low <= value <= high

    def holds(self, event: Event) -> bool:
        value = field_value(event, self.field)
        return value is not None and self._test(value)


class Before(_Model):
    """What must have happened before the matching event, for the same group."""

    match: list[Condition] = Field(min_length=1)
    min_events: int = Field(ge=1)


class Rule(_Model):
    id: Id
    version: int = Field(ge=1)
    title: Text
    description: Text
    sources: list[Text] = Field(min_length=1)
    severity: Severity
    confidence: float = Field(gt=0, le=1)
    technique: Text
    match: list[Condition] = Field(min_length=1)
    group_by: list[Text] = Field(min_length=1)
    window_minutes: int = Field(ge=1, le=1440)
    min_events: int = Field(default=1, ge=1)
    distinct: Text | None = None
    after: Before | None = None
    false_positives: Text
    advice: Text

    @model_validator(mode="after")
    def _check(self) -> Self:
        for name in [*self.group_by, *([self.distinct] if self.distinct else [])]:
            _check_field(name)
        if self.after is not None and (self.min_events > 1 or self.distinct):
            raise ValueError("a rule with `after` fires on single events")
        return self


class SourceFindings(_Model):
    """From which level a finding of another tool raises an alert, and how serious it is."""

    min_level: int
    confidence: float = Field(gt=0, le=1)
    severity: dict[int, Severity] = Field(min_length=1)

    def severity_of(self, level: int) -> Severity | None:
        if level < self.min_level:
            return None
        reached = [start for start in self.severity if start <= level]
        return self.severity[max(reached)] if reached else None


class RuleSet(_Model):
    config_version: Text
    source_findings: dict[str, SourceFindings]
    techniques: dict[str, Text]
    rules: list[Rule]
    sha256: Text

    @model_validator(mode="after")
    def _check(self) -> Self:
        ids = [r.id for r in self.rules]
        if len(ids) != len(set(ids)):
            raise ValueError("rule IDs must be unique")
        unknown = {r.technique for r in self.rules} - set(self.techniques)
        if unknown:
            raise ValueError(f"techniques without a name: {sorted(unknown)}")
        return self

    def attack_type(self, technique_id: str | None) -> str | None:
        """The technique's name; a sub-technique (T1110.001) counts as its parent."""
        return self.techniques.get((technique_id or "").split(".")[0])

    def for_source(self, dataset_id: str) -> list[Rule]:
        return [r for r in self.rules if dataset_id in r.sources]

    def detection(self, rule: Rule) -> Detection:
        return Detection(
            rule_id=rule.id,
            rule_version=str(rule.version),
            source="icd_rule",
            title=rule.title,
            severity=rule.severity,
            confidence=rule.confidence,
            attack_type=self.techniques[rule.technique],
            technique_id=rule.technique,
        )


def load_rules(path: Path = RULES_PATH) -> RuleSet:
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    return RuleSet(**tomllib.loads(raw.decode("utf-8")), sha256=hashlib.sha256(raw).hexdigest())


@cache
def active_rules() -> RuleSet:
    return load_rules()
