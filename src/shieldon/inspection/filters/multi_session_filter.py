"""Challenges clients that open many sessions."""

from typing import final

from shieldon.contracts.counter_store import CounterStore
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.enums.stage_cost import StageCost
from shieldon.enums.stage_kind import StageKind
from shieldon.inspection.described_stage import DescribedStage
from shieldon.inspection.resettable import Resettable
from shieldon.inspection.stage_description import StageDescription
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.net.ip_address import IpAddress


@final
class MultiSessionFilter(DescribedStage, Resettable):
    """Challenges clients that open many sessions.

    A browser keeps its session cookie; a bot that drops cookies starts a
    new session on every request. Sessions active within the last
    ``window`` seconds are tracked per client; a session beyond the first
    ``limit`` is challenged. Visitors without a session are left alone (the
    2.x "session" filter).

    Many people behind one NAT share an address, so keep the limit generous
    or leave this filter off for such audiences.

    Passing a challenge empties the client's pool (``reset()``), as it
    starts the counting filters over: the session that solved the CAPTCHA
    joins first, and a client that keeps dropping its cookie is challenged
    again after ``limit`` more sessions.
    """

    def __init__(
        self,
        counters: CounterStore,
        limit: int = 5,
        window: int = 3600,
        ipv6_prefix: int = 64,
    ) -> None:
        """Raise ValueError when a number is below one."""
        IpAddress.assert_ipv6_prefix(ipv6_prefix)

        if limit < 1 or window < 1:
            msg = "The session limit and window must be at least 1."
            raise ValueError(msg)

        self._counters = counters
        self._limit = limit
        self._window = window
        self._ipv6_prefix = ipv6_prefix

    @classmethod
    def describe(cls) -> StageDescription:
        return StageDescription(
            id="multi_session",
            name="Sessions per client",
            description=(
                "Challenges a client that opens more sessions than allowed, as bots dropping "
                "their cookies do. Needs the session_id reader given to Shieldon's middleware; "
                "people behind one shared address share the limit. One counter write per "
                "request with a session."
            ),
            kind=StageKind.FILTER,
            verdicts=[Action.CHALLENGE],
            cost=StageCost.COUNTERS,
            settings=["filters.multi_session."],
        )

    def inspect(self, visitor: Visitor) -> Verdict | None:
        if not visitor.session_id:
            return None

        position = self._counters.touch(self._pool(visitor), visitor.session_id, self._window)

        if position <= self._limit:
            return None

        return Verdict.challenge(
            Reason.TOO_MANY_SESSIONS, None, {"limit": self._limit, "period": self._window}
        )

    def reset(self, visitor: Visitor) -> None:
        self._counters.forget_pool(self._pool(visitor))

    def _pool(self, visitor: Visitor) -> str:
        return "shieldon:sessions:" + IpAddress.client_key(visitor.ip, self._ipv6_prefix)
