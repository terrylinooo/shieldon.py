"""The scheduled clean-up: delete expired rules and old log entries."""

from datetime import datetime
from typing import Final, final

from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.clock import Clock
from shieldon.contracts.event_dispatcher import EventDispatcherInterface
from shieldon.contracts.log_repository import LogRepository
from shieldon.contracts.rule_repository import RuleRepository
from shieldon.events.expired_pruned import ExpiredPruned


@final
class PruneExpired:
    """The scheduled clean-up: delete expired rules and logs older than the retention.

    Never on the request path.
    """

    # A hundred years: enough for any retention, small enough to subtract.
    MAX_LOG_DAYS: Final = 36_500

    __slots__ = ("_clock", "_events", "_logs", "_rules")

    def __init__(
        self,
        rules: RuleRepository,
        logs: LogRepository,
        clock: Clock,
        events: EventDispatcherInterface | None = None,
    ) -> None:
        self._rules = rules
        self._logs = logs
        self._clock = clock
        self._events = events

    def __call__(self, log_days: int | None) -> ExpiredPruned:
        """Prune, keeping ``log_days`` days of logs (None keeps them all).

        Raises ValueError when ``log_days`` is below one or above MAX_LOG_DAYS.
        """
        if log_days is not None and (log_days < 1 or log_days > self.MAX_LOG_DAYS):
            msg = f"Logs must be kept between 1 and {self.MAX_LOG_DAYS} days, {log_days} given."
            raise ValueError(msg)

        now = self._clock.now()
        pruned = ExpiredPruned(
            self._rules.prune(now),
            0 if log_days is None else self._logs.prune(_before(now, log_days * 86400)),
        )

        if self._events is not None:
            self._events.dispatch(pruned)

        return pruned


def _before(now: datetime, seconds: int) -> datetime:
    return Timestamp.at(Timestamp.of(now) - seconds)
