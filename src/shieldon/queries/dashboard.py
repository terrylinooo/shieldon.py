"""The figures on the admin panel's dashboard."""

from dataclasses import dataclass
from datetime import datetime
from typing import ClassVar, final

from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.clock import Clock
from shieldon.contracts.log_repository import LogRepository
from shieldon.contracts.rule_repository import RuleRepository
from shieldon.enums.action import Action
from shieldon.enums.rule_type import RuleType
from shieldon.logs.log_query import LogQuery
from shieldon.queries.daily_count import DailyCount
from shieldon.queries.dashboard_stats import DashboardStats


@final
@dataclass(frozen=True, slots=True)
class Dashboard:
    """The figures on the admin panel's dashboard.

    The active rules by type, what the firewall did in the last day and the
    last ``days`` days, and how many requests it stopped in each of those
    days.

    Days are the 24-hour spans ending with the current second, not calendar
    days, so no time zone is involved: the panel labels them in the reader's
    own. Every figure is one count on the stores, 3 + 2 x actions + ``days``
    in all (about twenty for a week, a hundred and more for MAX_DAYS), so
    this belongs in the panel, never on the request path.
    """

    MAX_DAYS: ClassVar[int] = 90
    _DAY: ClassVar[int] = 86_400

    rules: RuleRepository
    logs: LogRepository
    clock: Clock
    days: int = 7

    def __post_init__(self) -> None:
        """Raise ValueError when ``days`` is not between 1 and MAX_DAYS."""
        if self.days < 1 or self.days > self.MAX_DAYS:
            msg = f"The dashboard covers between 1 and {self.MAX_DAYS} days, {self.days} given."
            raise ValueError(msg)

    def __call__(self) -> DashboardStats:
        now = self.clock.now()
        # "until" is exclusive: end a second after now so the entries of
        # this very second are counted too.
        end = Timestamp.of(now) + 1
        start = end - self.days * self._DAY

        rules = {rule_type.value: self.rules.count(rule_type) for rule_type in RuleType}
        daily = tuple(
            DailyCount(self._at(since), self._count(since, since + self._DAY))
            for since in range(start, end, self._DAY)
        )

        return DashboardStats(
            now,
            self.days,
            rules,
            self._by_action(end - self._DAY, end),
            self._by_action(start, end),
            daily,
        )

    def _by_action(self, since: int, until: int) -> dict[str, int]:
        return {action.value: self._count(since, until, action) for action in Action}

    def _count(self, since: int, until: int, action: Action | None = None) -> int:
        return self.logs.count(
            LogQuery(action=action, since=self._at(since), until=self._at(until))
        )

    def _at(self, timestamp: int) -> datetime:
        """PHP's ``$clock->now()->setTimestamp()``: the moment, in the clock's own time zone."""
        return Timestamp.at(timestamp).astimezone(self.clock.now().tzinfo)
