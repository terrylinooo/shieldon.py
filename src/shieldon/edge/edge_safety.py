"""The addresses an edge firewall must never be told to block."""

from collections.abc import Callable, Iterable
from typing import Final, final

from shieldon import _php
from shieldon.edge.edge_entry import EdgeEntry
from shieldon.edge.invalid_edge_setting import InvalidEdgeSetting
from shieldon.enums.edge_exclusion import EdgeExclusion
from shieldon.net.ip_range import IpRange


@final
class EdgeSafety:
    """The addresses an edge firewall must never be told to block.

    Whatever the firewall decided about them:

    - Special-purpose ranges (``RESERVED``): private, loopback, link-local,
      documentation, multicast and the like. Pushed to the edge they would
      block nothing from the internet, or something of your own.
    - ``never_block``: addresses and ranges you list, such as the server's
      own addresses, its load balancers or the office.
    - ``allowed``: the allow list (IpRule's ``allow``); a ban of an allowed
      address is a mistake the edge must not repeat for every visitor.
    - ``is_trusted_bot``: a verified crawler (``TrustedBotRule.is_verified``).

    An entry is refused when it shares any address with one of them, so a
    range a driver widened an address to never covers a protected address.
    """

    # Not globally reachable, from the IANA special-purpose registries
    # (https://www.iana.org/assignments/iana-ipv4-special-registry/,
    # https://www.iana.org/assignments/iana-ipv6-special-registry/), plus
    # multicast and the IPv4 reserved block. 2001::/23 is refused whole,
    # though a few addresses in it are reachable: refusing too much only
    # leaves a ban to the firewall.
    RESERVED: Final = (
        "0.0.0.0/8",
        "10.0.0.0/8",
        "100.64.0.0/10",
        "127.0.0.0/8",
        "169.254.0.0/16",
        "172.16.0.0/12",
        "192.0.0.0/24",
        "192.0.2.0/24",
        "192.88.99.0/24",
        "192.168.0.0/16",
        "198.18.0.0/15",
        "198.51.100.0/24",
        "203.0.113.0/24",
        "224.0.0.0/4",
        "240.0.0.0/4",
        "::/128",
        "::1/128",
        "64:ff9b:1::/48",
        "100::/64",
        "2001::/23",
        "2001:db8::/32",
        "3fff::/20",
        "5f00::/16",
        "fc00::/7",
        "fe80::/10",
        "ff00::/8",
    )

    def __init__(
        self,
        never_block: Iterable[object] = (),
        allowed: Iterable[object] = (),
        is_trusted_bot: Callable[[str], bool] | None = None,
    ) -> None:
        """Raise InvalidEdgeSetting when an entry of ``never_block`` or ``allowed`` is invalid.

        ``is_trusted_bot`` is given a single address and says whether it is a
        verified crawler.
        """
        self._reserved = [IpRange.parse(r) for r in self.RESERVED]
        self._never_block = _ranges(never_block, "never_block")
        self._allowed = _ranges(allowed, "allowed")
        self._is_trusted_bot = is_trusted_bot

    def exclusion(self, entry: EdgeEntry) -> EdgeExclusion | None:
        """Why ``entry`` must not be pushed, or None when it may be."""
        candidate = entry.range()

        if _overlaps(candidate, self._reserved):
            return EdgeExclusion.RESERVED
        if _overlaps(candidate, self._never_block):
            return EdgeExclusion.NEVER_BLOCK
        if _overlaps(candidate, self._allowed):
            return EdgeExclusion.ALLOWED
        if (
            self._is_trusted_bot is not None
            and candidate.is_single_address()
            and self._is_trusted_bot(entry.notation())
        ):
            return EdgeExclusion.TRUSTED_BOT
        return None


def _overlaps(candidate: IpRange, ranges: list[IpRange]) -> bool:
    return any(candidate.overlaps(other) for other in ranges)


def _ranges(entries: Iterable[object], key: str) -> list[IpRange]:
    ranges: list[IpRange] = []

    for entry in entries:
        parsed = _parse(entry)
        if parsed is None:
            given = f'"{entry}"' if isinstance(entry, str) else _php.debug_type(entry)
            msg = f"Every entry of {key} must be an IP address or CIDR range, {given} given."
            raise InvalidEdgeSetting(msg, key)
        ranges.append(parsed)

    return ranges


def _parse(entry: object) -> IpRange | None:
    if not isinstance(entry, str):
        return None
    try:
        return IpRange.parse(entry)
    except ValueError:
        return None
