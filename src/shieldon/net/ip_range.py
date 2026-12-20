"""One IP address or CIDR range, IPv4 or IPv6."""

import re
from dataclasses import dataclass, field
from typing import Final, Self, final

from shieldon import _php
from shieldon.net.ip_address import V4_MAPPED_PREFIX, IpAddress, inet_ntop, inet_pton, mask

_PREFIX: Final = re.compile(r"(?:0|[1-9][0-9]{0,2})")


@final
@dataclass(frozen=True, slots=True, init=False)
class IpRange:
    """One IP address or CIDR range, IPv4 or IPv6.

    Build it with ``IpRange.parse()``; ``IpRange(notation)`` is the same.
    """

    notation: str
    _network: bytes = field(repr=False)
    _mask: int = field(repr=False)
    _prefix: int = field(repr=False)

    def __init__(self, notation: str) -> None:
        """Raise ValueError when the notation is not valid; see ``parse()``."""
        notation = _php.trim(notation)
        parts = notation.split("/", 1)
        packed = inet_pton(parts[0])

        if packed is None:
            raise _invalid(notation)

        bits = len(packed) * 8
        prefix = bits

        if len(parts) == 2:
            if _PREFIX.fullmatch(parts[1]) is None or int(parts[1]) > bits:
                raise _invalid(notation)
            prefix = int(parts[1])

        # ::ffff:192.0.2.0/120 describes IPv4 addresses; store it as IPv4 so it
        # matches the canonical form IpAddress.pack() returns.
        if bits == 128 and prefix >= 96 and packed.startswith(V4_MAPPED_PREFIX):
            packed = packed[12:]
            prefix -= 96

        object.__setattr__(self, "notation", notation)
        object.__setattr__(self, "_network", mask(packed, prefix))
        object.__setattr__(self, "_mask", int.from_bytes(mask(b"\xff" * len(packed), prefix)))
        object.__setattr__(self, "_prefix", prefix)

    @classmethod
    def parse(cls, notation: str) -> Self:
        """Parse "192.0.2.1", "192.0.2.0/24", "2001:db8::1" or "2001:db8::/32".

        Addresses are compared in ``IpAddress.pack()`` form, where
        IPv4-mapped addresses are plain IPv4. A mapped range of /96 or
        longer (::ffff:192.0.2.0/120) is therefore stored as IPv4, but a
        wider IPv6 range that merely covers the mapped block (::/0,
        ::ffff:0:0/80) never matches a mapped address: list IPv4 ranges for
        IPv4 clients.

        Raises ValueError when the notation is not valid.
        """
        return cls(notation)

    def contains(self, ip: str) -> bool:
        packed = IpAddress.pack(ip)
        return packed is not None and self.contains_packed(packed)

    def contains_packed(self, packed: bytes) -> bool:
        """Whether the range holds ``packed``, an address in ``IpAddress.pack()`` form."""
        return len(packed) == len(self._network) and (
            int.from_bytes(packed) & self._mask
        ) == int.from_bytes(self._network)

    def is_single_address(self) -> bool:
        return self._prefix == len(self._network) * 8

    def is_ipv4(self) -> bool:
        return len(self._network) == 4

    def prefix(self) -> int:
        return self._prefix

    def cidr(self) -> str:
        """The canonical CIDR form, the network address and its prefix.

        "192.0.2.0/24", "2001:db8::/32", "192.0.2.1/32": the same however the
        range was written.
        """
        return f"{inet_ntop(self._network)}/{self._prefix}"

    def overlaps(self, other: "IpRange") -> bool:
        """Whether the two ranges share at least one address.

        One of them holds the other, since CIDR ranges never partly overlap.
        An IPv4 and an IPv6 range never do.
        """
        if len(self._network) != len(other._network):
            return False

        prefix = min(self._prefix, other._prefix)
        return mask(self._network, prefix) == mask(other._network, prefix)

    @staticmethod
    def mask(packed: bytes, prefix: int) -> bytes:
        """The network part of a binary address: its first ``prefix`` bits, the rest zeroed."""
        return mask(packed, prefix)


def _invalid(notation: str) -> ValueError:
    return ValueError(f'"{notation}" is not a valid IP address or CIDR range.')
