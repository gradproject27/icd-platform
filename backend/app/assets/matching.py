"""Which asset is this host or address, at this time (P0-07).

Rules, in order:
1. An identifier counts only while it was valid (valid_from <= time < valid_to).
2. A host name or a fixed address that belongs to one asset is a match.
3. An address that is not fixed (DHCP, NAT) never identifies an asset by itself: the match is
   `uncertain`, shown to people, and never used to make a score lower or an action automatic.
4. Names that point to different assets, or one name held by two, are `ambiguous`. No asset is
   picked, but `protected` stays true if any candidate is protected, so doubt is never less safe.
"""

import ipaddress
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from functools import cached_property

from app.assets.schemas import Asset, AssetMatch, normalize_hostname
from app.assets.weakness import Weakness


@dataclass(frozen=True)
class _Held:
    asset: Asset
    fixed: bool
    valid_from: datetime | None
    valid_to: datetime | None

    def at(self, when: datetime) -> bool:
        return (self.valid_from is None or self.valid_from <= when) and (
            self.valid_to is None or when < self.valid_to
        )


def _name(asset: Asset) -> str:
    return f"{asset.asset_id} (tier {asset.criticality_tier}{', protected' * asset.protected})"


def _match(status: str, explanation: str, asset: Asset) -> AssetMatch:
    return AssetMatch(
        status=status,
        explanation=explanation,
        asset_id=asset.asset_id,
        asset_version=asset.version,
        owner=asset.owner,
        business_function=asset.business_function,
        criticality_tier=asset.criticality_tier,
        environment=asset.environment,
        protected=asset.protected,
        impact_confirmed=asset.rating_status == "confirmed",
    )


@dataclass
class AssetIndex:
    """The register in memory, for matching many events. An empty register knows nothing."""

    held: Mapping[tuple[str, str], list[_Held]] = field(default_factory=dict)
    # The verified weaknesses by asset ID, where the risk needs them (incidents/store.py).
    weaknesses: Mapping[str, Sequence[Weakness]] = field(default_factory=dict)

    @classmethod
    def build(cls, assets: Iterable[Asset]) -> "AssetIndex":
        held: dict[tuple[str, str], list[_Held]] = {}
        for asset in assets:
            for i in asset.identifiers:
                held.setdefault((i.kind, i.value), []).append(
                    _Held(asset, i.fixed, i.valid_from, i.valid_to)
                )
        return cls(held)

    def _find(self, kind: str, value: str, when: datetime) -> list[_Held]:
        return [h for h in self.held.get((kind, value), []) if h.at(when)]

    def knows_address(self, address: object, when: datetime) -> bool:
        """The organisation owns this address at that time, whatever network it is in."""
        return bool(self._find("ip", str(address), when))

    @cached_property
    def by_id(self) -> dict[str, Asset]:
        return {h.asset.asset_id: h.asset for held in self.held.values() for h in held}

    def match(self, host: str | None, ip: object | None, when: datetime) -> AssetMatch:
        """The asset named by a host name and/or an address at `when`.

        `host` may itself be an address: flow records have no host name, so the response engine
        names the target by its destination address."""
        if host is not None:
            try:
                ip, host = ipaddress.ip_address(host.strip()), None
            except ValueError:
                pass
        by_host = self._find("hostname", normalize_hostname(host), when) if host else []
        by_ip = self._find("ip", str(ip), when) if ip is not None else []
        found = {h.asset.asset_id: h.asset for h in (*by_host, *by_ip)}
        shown = " / ".join(str(v) for v in (host, ip) if v is not None) or "nothing"
        if not found:
            return AssetMatch(status="unknown", explanation=f"{shown} is not in the asset register")
        if len(found) > 1:
            names = ", ".join(_name(a) for _, a in sorted(found.items()))
            return AssetMatch(
                status="ambiguous",
                explanation=f"{shown} points to more than one asset: {names}",
                protected=any(a.protected for a in found.values()),
            )
        [asset] = found.values()
        if by_host:
            return _match("matched", f"host name {host} belongs to {_name(asset)}", asset)
        if by_ip[0].fixed:
            return _match("matched", f"fixed address {ip} belongs to {_name(asset)}", asset)
        if host:
            text = f"host name {host} is not registered; address {ip} was last {_name(asset)}"
        else:
            text = f"address {ip} was assigned to {_name(asset)}, but it is not a fixed address"
        return _match("uncertain", text, asset)
