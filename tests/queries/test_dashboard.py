"""DashboardTest.php."""

from collections.abc import Callable
from datetime import datetime, timedelta, timezone, tzinfo

import pytest

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.clock.timestamp import Timestamp
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.logs.log_entry import LogEntry
from shieldon.queries.daily_count import DailyCount
from shieldon.queries.dashboard import Dashboard
from shieldon.rules.rule import Rule
from shieldon.storage.in_memory_log_repository import InMemoryLogRepository
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock(1_728_000_000)


@pytest.fixture
def rules(clock: FrozenClock) -> InMemoryRuleRepository:
    return InMemoryRuleRepository(clock)


@pytest.fixture
def logs() -> InMemoryLogRepository:
    return InMemoryLogRepository()


@pytest.fixture
def log(clock: FrozenClock, logs: InMemoryLogRepository) -> Callable[[Action, int], None]:
    def append(action: Action, seconds_ago: int) -> None:
        logs.append(
            LogEntry(
                "192.0.2.9",
                action,
                Reason.MINUTELY_LIMIT,
                clock.now() - timedelta(seconds=seconds_ago),
            )
        )

    return append


def test_counts_the_active_rules_by_type(
    rules: InMemoryRuleRepository, logs: InMemoryLogRepository, clock: FrozenClock
) -> None:
    now = clock.now()
    hour = timedelta(hours=1)
    rules.save(Rule.allow("192.0.2.1", now))
    rules.save(Rule.deny("192.0.2.2", Reason.MANUAL_BAN, now))
    rules.save(Rule.deny("192.0.2.3", Reason.MANUAL_BAN, now))
    rules.save(Rule.temporary_deny("192.0.2.4", Reason.MINUTELY_LIMIT, now - 2 * hour, now - hour))
    rules.save(Rule.temporary_deny("192.0.2.5", Reason.MINUTELY_LIMIT, now, now + hour))

    assert Dashboard(rules, logs, clock)().rules == {
        "allow": 1,
        "deny": 2,
        "temporary_deny": 1,
    }


def test_counts_the_logs_of_the_last_day_and_the_period_by_action(
    rules: InMemoryRuleRepository,
    logs: InMemoryLogRepository,
    clock: FrozenClock,
    log: Callable[[Action, int], None],
) -> None:
    log(Action.DENY, 0)
    log(Action.DENY, 86_399)
    log(Action.CHALLENGE, 86_400)
    log(Action.QUEUE, 3 * 86_400)
    log(Action.DENY, 7 * 86_400)

    stats = Dashboard(rules, logs, clock)()

    assert stats.generated_at == clock.now()
    assert stats.days == 7
    assert stats.last_day == {"allow": 0, "deny": 2, "challenge": 0, "queue": 0}
    assert stats.period == {"allow": 0, "deny": 2, "challenge": 1, "queue": 1}
    assert list(stats.period) == ["allow", "deny", "challenge", "queue"]


def test_counts_the_logs_of_each_24_hours_ending_with_the_current_second_oldest_first(
    rules: InMemoryRuleRepository,
    logs: InMemoryLogRepository,
    clock: FrozenClock,
    log: Callable[[Action, int], None],
) -> None:
    log(Action.DENY, 0)
    log(Action.DENY, 86_401)
    log(Action.CHALLENGE, 86_401)
    log(Action.DENY, 2 * 86_400 + 5)

    end = Timestamp.of(clock.now()) + 1
    daily = Dashboard(rules, logs, clock, days=3)().daily

    assert daily == (
        DailyCount(Timestamp.at(end - 3 * 86_400), 1),
        DailyCount(Timestamp.at(end - 2 * 86_400), 2),
        DailyCount(Timestamp.at(end - 86_400), 1),
    )


@pytest.mark.parametrize("days", [0, 91])
def test_refuses_a_period_it_was_not_made_for(
    rules: InMemoryRuleRepository, logs: InMemoryLogRepository, clock: FrozenClock, days: int
) -> None:
    with pytest.raises(ValueError, match=r"^The dashboard covers between 1 and 90 days"):
        Dashboard(rules, logs, clock, days)


# -- Python only -------------------------------------------------------------


class ZonedClock:
    """The time of a FrozenClock, in another time zone."""

    def __init__(self, clock: FrozenClock, zone: tzinfo) -> None:
        self._clock = clock
        self._zone = zone

    def now(self) -> datetime:
        return self._clock.now().astimezone(self._zone)


def test_labels_the_days_in_the_time_zone_of_its_clock(
    rules: InMemoryRuleRepository, logs: InMemoryLogRepository
) -> None:
    clock = ZonedClock(FrozenClock(1_728_000_000), timezone(timedelta(hours=8)))
    since = Dashboard(rules, logs, clock, days=1)().daily[0].since

    assert since.utcoffset() == timedelta(hours=8)
    assert since == Timestamp.at(1_728_000_001 - 86_400)
