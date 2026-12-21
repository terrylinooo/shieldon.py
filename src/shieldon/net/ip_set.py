"""A list of IP addresses and CIDR ranges, matched quickly."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Self, final

from shieldon import _php
from shieldon.net.ip_address import IpAddress
from shieldon.net.ip_range import IpRange


@final
@dataclass(frozen=True, slots=True, init=False)
class IpSet:
    """A list of IP addresses and CIDR ranges, matched quickly.

    Single addresses go into a dict (one lookup however long the list);
    ranges are checked one by one. Build it with ``IpSet.of()``;
    ``IpSet(entries)`` is the same.
    """

    _addresses: Mapping[bytes, str]
    _ranges: tuple[IpRange, ...]

    def __init__(self, entries: Iterable[object] = ()) -> None:
        """Raise ValueError when an entry is not a valid address or range.

        Raise TypeError when ``entries`` is one string rather than a list.
        """
        _php.refuse_one_string(entries, "The IP list")
        addresses: dict[bytes, str] = {}
        ranges: list[IpRange] = []

        for entry in entries:
            if not isinstance(entry, str):
                msg = f"IP lists must contain strings, {_php.debug_type(entry)} given."
                raise ValueError(msg)

            parsed = IpRange.parse(entry)

            if parsed.is_single_address():
                packed = IpAddress.pack(_php.trim(entry).split("/", 1)[0])
                addresses[packed or b""] = parsed.notation
            else:
                ranges.append(parsed)

        object.__setattr__(self, "_addresses", MappingProxyType(addresses))
        object.__setattr__(self, "_ranges", tuple(ranges))

    @classmethod
    def of(cls, entries: Iterable[object]) -> Self:
        """Raise ValueError when an entry is not a valid address or range."""
        return cls(entries)

    def is_empty(self) -> bool:
        return not self._addresses and not self._ranges

    def match(self, ip: str) -> str | None:
        """The entry that contains ``ip``, as it was written, or None."""
        packed = IpAddress.pack(ip)

        if packed is None:
            return None

        found = self._addresses.get(packed)
        if found is not None:
            return found

        for entry in self._ranges:
            if entry.contains_packed(packed):
                return entry.notation

        return None

    def contains(self, ip: str) -> bool:
        return self.match(ip) is not None
