"""Caps how many visitors are online at once; the rest wait in a queue."""

from typing import final

from shieldon.contracts.counter_store import CounterStore
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.enums.stage_cost import StageCost
from shieldon.enums.stage_kind import StageKind
from shieldon.inspection.described_stage import DescribedStage
from shieldon.inspection.stage_description import StageDescription
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.net.ip_address import IpAddress


@final
class SessionLimitFilter(DescribedStage):
    """Caps how many visitors are online at once; the rest wait in a queue.

    A visitor is online from their first request until ``period`` seconds
    after their last. Visitors are admitted in arrival order: the first
    ``limit`` are let through, later ones get a queue verdict whose
    ``position`` context says how many visitors are ahead of them. As online
    visitors leave, queued ones move up.

    Visitors are identified by session id, or by client (an IPv4 address or
    an IPv6 network of ``ipv6_prefix`` bits) when they have none. A new
    session id (after login, for instance) joins at the end.

    A session id is whatever the application's session layer hands out, and
    frameworks start a fresh session for every request without a session
    cookie. A bot that drops cookies therefore takes a new seat on every
    request and can fill the pool from a handful of addresses, queueing
    every real visitor; 2.x behaved the same. Run this filter behind the
    frequency filter, and size the frequency limits with that in mind.

    2.x let in only ``limit - 1`` visitors; this filter lets in exactly
    ``limit``.
    """

    def __init__(
        self,
        counters: CounterStore,
        limit: int = 1000,
        period: int = 300,
        ipv6_prefix: int = 64,
    ) -> None:
        """Raise ValueError when a number is below one."""
        IpAddress.assert_ipv6_prefix(ipv6_prefix)

        if limit < 1 or period < 1:
            msg = "The online limit and period must be at least 1."
            raise ValueError(msg)

        self._counters = counters
        self._limit = limit
        self._period = period
        self._ipv6_prefix = ipv6_prefix

    @classmethod
    def describe(cls) -> StageDescription:
        return StageDescription(
            id="session_limit",
            name="Online visitors",
            description=(
                "Lets a set number of visitors be online at once; the others wait in a queue "
                "and move up as visitors leave. Keep the frequency filter in front: a bot that "
                "drops its cookie takes a seat per request. One counter write per request."
            ),
            kind=StageKind.FILTER,
            verdicts=[Action.QUEUE],
            cost=StageCost.COUNTERS,
            settings=["filters.session_limit."],
        )

    def inspect(self, visitor: Visitor) -> Verdict | None:
        if visitor.session_id:
            member = "session:" + visitor.session_id
        else:
            member = "ip:" + IpAddress.client_key(visitor.ip, self._ipv6_prefix)

        position = self._counters.touch("shieldon:online", member, self._period)

        if position <= self._limit:
            return None

        return Verdict.queue(
            Reason.ONLINE_LIMIT_REACHED,
            {"position": position - self._limit, "limit": self._limit},
        )
