"""Challenges clients that request pages too often."""

from typing import final

from shieldon.contracts.clock import Clock
from shieldon.contracts.counter_store import CounterStore
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.enums.stage_cost import StageCost
from shieldon.enums.stage_kind import StageKind
from shieldon.inspection.described_stage import DescribedStage
from shieldon.inspection.filters.window import Window
from shieldon.inspection.resettable import Resettable
from shieldon.inspection.stage_description import StageDescription
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.net.ip_address import IpAddress


@final
class FrequencyFilter(DescribedStage, Resettable):
    """Challenges clients that request pages too often.

    Each limit counts requests per client in a fixed window (a second, a
    minute, an hour, a day); a request over any limit is challenged. None
    turns a limit off. Every request is counted in every window, so the cost
    is one atomic increment per enabled limit.

    When several limits trip, the verdict reports the one that blocks the
    client longest, so its ``retry_after`` is when every tripped window has
    closed. Windows share the epoch as their origin, so that is the longest
    tripped window. Context: ``limit``, ``period`` (seconds) and
    ``retry_after`` (seconds until that window closes).
    """

    def __init__(
        self,
        counters: CounterStore,
        clock: Clock,
        per_second: int | None = None,
        per_minute: int | None = None,
        per_hour: int | None = None,
        per_day: int | None = None,
        ipv6_prefix: int = 64,
    ) -> None:
        """Raise ValueError when a limit is below one or the IPv6 prefix is out of range."""
        IpAddress.assert_ipv6_prefix(ipv6_prefix)

        limits: list[tuple[Window, int, Reason]] = []

        for seconds, limit, reason in (
            (1, per_second, Reason.SECONDLY_LIMIT),
            (60, per_minute, Reason.MINUTELY_LIMIT),
            (3600, per_hour, Reason.HOURLY_LIMIT),
            (86400, per_day, Reason.DAILY_LIMIT),
        ):
            if limit is None:
                continue

            if limit < 1:
                msg = f"Frequency limits must be at least 1 or None, {limit} given."
                raise ValueError(msg)

            limits.append((Window(counters, clock, seconds), limit, reason))

        self._limits = tuple(limits)
        self._ipv6_prefix = ipv6_prefix

    @classmethod
    def describe(cls) -> StageDescription:
        return StageDescription(
            id="frequency",
            name="Request frequency",
            description=(
                "Challenges a client (an IPv4 address or an IPv6 network) that sends more "
                "requests a second, a minute, an hour or a day than allowed. One counter write "
                "per limit on every request."
            ),
            kind=StageKind.FILTER,
            verdicts=[Action.CHALLENGE],
            cost=StageCost.COUNTERS,
            settings=["filters.frequency."],
        )

    def inspect(self, visitor: Visitor) -> Verdict | None:
        client = IpAddress.client_key(visitor.ip, self._ipv6_prefix)
        tripped: tuple[Reason, int, int, int] | None = None

        # Every window is counted, even after one trips, so each stays accurate.
        for window, limit, reason in self._limits:
            hits, retry_after = window.hit("frequency", client)

            if hits > limit and (tripped is None or retry_after >= tripped[3]):
                tripped = (reason, limit, window.seconds, retry_after)

        if tripped is None:
            return None

        reason, limit, period, retry_after = tripped

        return Verdict.challenge(
            reason, None, {"limit": limit, "period": period, "retry_after": retry_after}
        )

    def reset(self, visitor: Visitor) -> None:
        client = IpAddress.client_key(visitor.ip, self._ipv6_prefix)

        for window, _limit, _reason in self._limits:
            window.forget("frequency", client)
