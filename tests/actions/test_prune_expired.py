"""PruneExpiredTest.php: the scheduled clean-up."""

import sys
from dataclasses import dataclass

import pytest
from tests.fakes.recording_dispatcher import RecordingDispatcher

from shieldon.actions.prune_expired import PruneExpired
from shieldon.clock.frozen_clock import FrozenClock
from shieldon.clock.timestamp import Timestamp
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.events.expired_pruned import ExpiredPruned
from shieldon.logs.log_entry import LogEntry
from shieldon.logs.log_query import LogQuery
from shieldon.rules.rule import Rule
from shieldon.storage.in_memory_log_repository import InMemoryLogRepository
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository

NOW = 1_728_000_000


@dataclass
class Setup:
    rules: InMemoryRuleRepository
    logs: InMemoryLogRepository
    events: RecordingDispatcher
    prune: PruneExpired


@pytest.fixture
def s() -> Setup:
    clock = FrozenClock(NOW)
    rules = InMemoryRuleRepository(clock)
    logs = InMemoryLogRepository()
    events = RecordingDispatcher()

    at = Timestamp.at
    rules.save(
        Rule.temporary_deny("192.0.2.1", Reason.MINUTELY_LIMIT, at(NOW - 7200), at(NOW - 3600))
    )
    rules.save(Rule.temporary_deny("192.0.2.2", Reason.MINUTELY_LIMIT, at(NOW), at(NOW + 3600)))
    rules.save(Rule.deny("192.0.2.3", Reason.MANUAL_BAN, at(NOW - 366 * 86400)))

    for days_ago in (40, 31, 29, 0):
        logs.append(
            LogEntry("192.0.2.9", Action.DENY, Reason.IP_DENIED, at(NOW - days_ago * 86400))
        )

    return Setup(rules, logs, events, PruneExpired(rules, logs, clock, events))


def test_deletes_expired_rules_and_logs_older_than_the_retention(s: Setup) -> None:
    pruned = s.prune(30)

    assert pruned == ExpiredPruned(1, 2)
    assert s.rules.count() == 2
    assert s.logs.count(LogQuery()) == 2
    assert s.events.events == [pruned]


def test_keeps_every_log_entry_without_a_retention(s: Setup) -> None:
    assert s.prune(None) == ExpiredPruned(1, 0)
    assert s.logs.count(LogQuery()) == 4


@pytest.mark.parametrize("days", [0, PruneExpired.MAX_LOG_DAYS + 1, sys.maxsize])
def test_refuses_a_retention_below_one_day_or_beyond_a_hundred_years(s: Setup, days: int) -> None:
    with pytest.raises(ValueError, match=f"between 1 and 36500 days, {days} given"):
        s.prune(days)


def test_prunes_without_a_dispatcher(s: Setup) -> None:
    prune = PruneExpired(s.rules, s.logs, FrozenClock(NOW))

    assert prune(PruneExpired.MAX_LOG_DAYS) == ExpiredPruned(1, 0)
