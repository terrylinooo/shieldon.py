"""One address or CIDR range on an edge firewall's blocklist."""

from dataclasses import dataclass
from datetime import datetime
from typing import Self, final

from shieldon.clock.timestamp import Timestamp
from shieldon.enums.ip_family import IpFamily
from shieldon.enums.reason import Reason
from shieldon.net.ip_range import IpRange
from shieldon.rules.rule import Rule


@final
@dataclass(frozen=True, slots=True, init=False)
class EdgeEntry:
    """One address or CIDR range on an edge firewall's blocklist.

    Entries are compared by ``cidr``, the canonical CIDR form
    ("192.0.2.1/32", "2001:db8::/48"), so "192.0.2.1", "192.0.2.1/32" and
    "::ffff:192.0.2.1" are one entry. ``reason`` and ``since`` (when the ban
    began, to the second) come from the ban the entry was built from; an
    entry read back from a provider has neither.
    """

    cidr: str
    family: IpFamily
    reason: Reason | None
    since: datetime | None

    def __init__(
        self, range: str, reason: Reason | None = None, since: datetime | None = None
    ) -> None:
        """Raise ValueError when ``range`` is not an IP address or CIDR range."""
        parsed = IpRange.parse(range)

        object.__setattr__(self, "cidr", parsed.cidr())
        object.__setattr__(self, "family", IpFamily.V4 if parsed.is_ipv4() else IpFamily.V6)
        object.__setattr__(self, "reason", reason)
        object.__setattr__(self, "since", None if since is None else Timestamp.truncate(since))

    @classmethod
    def from_rule(cls, rule: Rule) -> Self:
        """The entry for a stored ban: its address, reason and creation time.

        For an escalated ban, the creation time is when it became permanent.
        """
        return cls(rule.ip, rule.reason, rule.created_at)

    def range(self) -> IpRange:
        return IpRange.parse(self.cidr)

    def is_single_address(self) -> bool:
        return self.range().is_single_address()

    def notation(self) -> str:
        """The address alone for a single address ("192.0.2.1"), the CIDR form otherwise.

        What most providers take.
        """
        return self.cidr.split("/", 1)[0] if self.is_single_address() else self.cidr
