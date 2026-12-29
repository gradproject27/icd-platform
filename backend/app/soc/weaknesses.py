"""The stored weaknesses that a risk may use, and the attacks that can use one."""

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.assets.weakness import Weakness
from app.correlation.config import load_config
from app.detection.rules import active_rules
from app.soc.models import VulnerabilityRow as V


def verified_weaknesses(session: Session, asset_ids: Iterable[str]) -> dict[str, list[Weakness]]:
    """An accepted weakness counts too: accepting the risk does not repair it."""
    found: dict[str, list[Weakness]] = {}
    for asset_id, name, attacks, fixed_on in session.execute(
        select(V.asset_id, V.cve, V.attacks, V.fixed_on)
        .where(V.asset_id.in_(list(asset_ids)), V.verified_at.is_not(None))
        .order_by(V.cve)
    ):
        found.setdefault(asset_id, []).append(Weakness(name, frozenset(attacks), fixed_on))
    return found


def attack_options() -> dict[str, str]:
    """What a person can choose from: ICD's rules, and the techniques that other tools report.
    Looking around uses no weakness, so reconnaissance is not offered."""
    rules, stage = active_rules(), load_config().stage
    found = {r.id: r.title for r in rules.rules if stage(rules.techniques[r.technique]) > 1}
    return found | {t: t for t in rules.techniques.values() if stage(t) > 1}
