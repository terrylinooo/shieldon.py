"""Allow and deny lists of IP addresses and CIDR ranges."""

from collections.abc import Iterable
from typing import final

from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.enums.stage_cost import StageCost
from shieldon.enums.stage_kind import StageKind
from shieldon.inspection.described_stage import DescribedStage
from shieldon.inspection.stage_description import StageDescription
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.net.ip_set import IpSet


@final
class IpRule(DescribedStage):
    """Allow and deny lists of IP addresses and CIDR ranges, IPv4 and IPv6.

    The allow list wins: an allowed visitor skips every later stage. With
    ``deny_all``, every visitor not on the allow list is denied (2.x strict
    mode).
    """

    def __init__(
        self,
        allow: Iterable[str] = (),
        deny: Iterable[str] = (),
        deny_all: bool = False,
    ) -> None:
        """Raise ValueError when an entry is not a valid address or range."""
        self._allow = IpSet.of(allow)
        self._deny = IpSet.of(deny)
        self._deny_all = deny_all

    @classmethod
    def describe(cls) -> StageDescription:
        return StageDescription(
            id="ip",
            name="IP addresses",
            description=(
                "Allows the addresses and ranges on its allow list, which then skip every later "
                "stage, and denies those on its deny list, or every address not allowed when "
                "that is on. Checked in memory."
            ),
            kind=StageKind.RULE,
            verdicts=[Action.ALLOW, Action.DENY],
            cost=StageCost.MEMORY,
            settings=["rules.ip."],
        )

    def inspect(self, visitor: Visitor) -> Verdict | None:
        match = self._allow.match(visitor.ip)

        if match is not None:
            return Verdict.allow(Reason.IP_ALLOWED, match)

        match = self._deny.match(visitor.ip)

        if match is not None:
            return Verdict.deny(Reason.IP_DENIED, match)

        if self._deny_all:
            return Verdict.deny(Reason.IP_DENIED, "not on the allow list")

        return None
