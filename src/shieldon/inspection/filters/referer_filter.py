"""Challenges clients that keep requesting pages without a Referer."""

from typing import final

from shieldon import _php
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
class RefererFilter(DescribedStage, Resettable):
    """Challenges clients that keep requesting pages without a Referer.

    People arrive without a Referer, then follow links that send one; a
    scraper that fetches URLs directly never does. Requests without a
    Referer are counted per client; more than ``limit`` within ``window``
    seconds are challenged.

    Unlike 2.x, there is no "seconds since the last visit" exemption: that
    needed a timestamp per IP and a second write on every request.
    """

    def __init__(
        self,
        counters: CounterStore,
        clock: Clock,
        limit: int = 10,
        window: int = 3600,
        ipv6_prefix: int = 64,
    ) -> None:
        """Raise ValueError when a number is below one."""
        IpAddress.assert_ipv6_prefix(ipv6_prefix)

        if limit < 1:
            msg = f"The referer limit must be at least 1, {limit} given."
            raise ValueError(msg)

        self._window = Window(counters, clock, window)
        self._limit = limit
        self._ipv6_prefix = ipv6_prefix

    @classmethod
    def describe(cls) -> StageDescription:
        return StageDescription(
            id="referer",
            name="Referer",
            description=(
                "Challenges clients that keep requesting pages without a Referer header, as "
                "scrapers fetching URLs directly do. One counter write per request without one."
            ),
            kind=StageKind.FILTER,
            verdicts=[Action.CHALLENGE],
            cost=StageCost.COUNTERS,
            settings=["filters.referer."],
        )

    def inspect(self, visitor: Visitor) -> Verdict | None:
        if _php.trim(visitor.header("referer") or "") != "":
            return None

        hits, retry_after = self._window.hit(
            "referer", IpAddress.client_key(visitor.ip, self._ipv6_prefix)
        )

        if hits <= self._limit:
            return None

        return Verdict.challenge(
            Reason.MISSING_REFERER,
            None,
            {"limit": self._limit, "period": self._window.seconds, "retry_after": retry_after},
        )

    def reset(self, visitor: Visitor) -> None:
        self._window.forget("referer", IpAddress.client_key(visitor.ip, self._ipv6_prefix))
