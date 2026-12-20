"""Denies visitors by the reverse DNS hostname of their IP."""

from collections.abc import Iterable
from typing import final

from shieldon.contracts.hostname_resolver import HostnameResolver
from shieldon.dns.forward_confirmation import ForwardConfirmation
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.enums.stage_cost import StageCost
from shieldon.enums.stage_kind import StageKind
from shieldon.inspection.described_stage import DescribedStage
from shieldon.inspection.rules.fragments import Fragments
from shieldon.inspection.stage_description import StageDescription
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.net.hostname import Hostname


@final
class RdnsRule(DescribedStage):
    """Denies visitors by the reverse DNS (PTR) hostname of their IP.

    - ``deny`` lists domains; a hostname equal to or under one is denied.
    - ``require_hostname`` denies addresses without a PTR record.
    - ``require_forward_match`` denies hostnames whose A/AAAA records do not
      point back to the visitor's IP (forward-confirmed reverse DNS).

    The two flags together are 2.x strict mode. Every inspection costs a DNS
    lookup, so give the rule a CachedResolver; with nothing configured it
    does no lookup at all.

    The cache is keyed by address, so a client that rotates through many
    addresses (an IPv6 /64 with a slow reverse zone it controls) misses it
    on every request and holds a worker for the system resolver's timeout
    each time. Unlike TrustedBotRule, this rule has no lookup budget: keep
    it off on sites reachable over IPv6 unless something in front of it (a
    CDN, a proxy rule) bounds how many new addresses one network can bring.
    """

    def __init__(
        self,
        resolver: HostnameResolver,
        deny: Iterable[object] = (),
        require_hostname: bool = False,
        require_forward_match: bool = False,
    ) -> None:
        """Raise ValueError when a domain is blank."""
        self._resolver = resolver
        self._deny = Fragments.of(deny, "rDNS domain")
        self._require_hostname = require_hostname
        self._require_forward_match = require_forward_match

    @classmethod
    def describe(cls) -> StageDescription:
        return StageDescription(
            id="rdns",
            name="Reverse DNS",
            description=(
                "Denies visitors by the reverse DNS hostname of their address: a listed domain "
                "or one under it (without regard to letter case), and, when those options are "
                "on, no hostname or one that does not resolve back. A DNS lookup for each new "
                "address (then cached) with no budget, so a client rotating IPv6 addresses can "
                "hold workers in slow lookups: turn it on only behind a CDN or a proxy rate "
                "limit."
            ),
            kind=StageKind.RULE,
            verdicts=[Action.DENY],
            cost=StageCost.DNS,
            settings=["rules.rdns."],
        )

    def inspect(self, visitor: Visitor) -> Verdict | None:
        if not self._deny and not self._require_hostname and not self._require_forward_match:
            return None

        hostname = self._resolver.hostname(visitor.ip)

        if hostname is None:
            if self._require_hostname or self._require_forward_match:
                return Verdict.deny(Reason.RDNS_DENIED, "no reverse DNS record")
            return None

        for domain in self._deny:
            if Hostname.is_within(hostname, domain):
                return Verdict.deny(Reason.RDNS_DENIED, hostname)

        if self._require_forward_match and not ForwardConfirmation.points_back(
            self._resolver, hostname, visitor.ip
        ):
            return Verdict.deny(Reason.RDNS_DENIED, hostname + " does not resolve back")

        return None
