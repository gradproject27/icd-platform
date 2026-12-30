"""When does a known weakness count for an attack (risk update, step 4).

It must be verified by a person, on the attacked asset, not repaired before the attack, and used by
this attack. CVSS and EPSS are not read here: they are information for people, never part of a risk.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from app.contracts import Event

_CVE = re.compile(r"CVE-\d{4}-\d{4,7}", re.IGNORECASE)
# Wazuh's own scanner reports that a weakness exists. That is not an attack that uses it.
_SCANNER = "vulnerability-detector"


@dataclass(frozen=True)
class Weakness:
    """A verified weakness of one asset."""

    name: str  # CVE or CWE ID
    attacks: frozenset[str]  # detection rules or ATT&CK techniques that use it
    fixed_on: date | None = None

    def used_by(self, event: Event) -> bool:
        # The day of the repair still counts: the hour is not known.
        if self.fixed_on is not None and event.timestamp.date() > self.fixed_on:
            return False
        names = {d.rule_id for d in event.detections} | {d.attack_type for d in event.detections}
        return bool(self.attacks & (names | {event.attack_type})) or self.name in named_cves(event)


def named_cves(event: Event) -> set[str]:
    """The CVE IDs that a security tool names in its finding. The log text itself is not read:
    the attacker writes it."""
    if _SCANNER in str(event.extra_fields.get("wazuh_groups") or ""):
        return set()
    return {c.upper() for d in event.detections for c in _CVE.findall(d.title)}


def used_weaknesses(event: Event, known: Iterable[Weakness]) -> list[str]:
    return sorted({w.name for w in known if w.used_by(event)})
