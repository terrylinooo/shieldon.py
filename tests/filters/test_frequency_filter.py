from typing import Any

import pytest

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.storage.in_memory_counter_store import InMemoryCounterStore


@pytest.fixture
def clock() -> FrozenClock:
    # 86400 * 20000: the start of a day, a minute, an hour and a second.
    return FrozenClock(1_728_000_000)


@pytest.fixture
def store(clock: FrozenClock) -> InMemoryCounterStore:
    return InMemoryCounterStore(clock)


def hits(frequency: FrequencyFilter, times: int, ip: str = "192.0.2.1") -> list[Verdict | None]:
    return [frequency.inspect(Visitor(ip)) for _ in range(times)]


def test_challenges_the_request_that_goes_over_the_per_second_limit(
    store: InMemoryCounterStore, clock: FrozenClock
) -> None:
    verdicts = hits(FrequencyFilter(store, clock, per_second=2), 3)
    third = verdicts[2]

    assert verdicts[:2] == [None, None]
    assert third is not None
    assert third.action is Action.CHALLENGE
    assert third.reason is Reason.SECONDLY_LIMIT
    assert third.context == {"limit": 2, "period": 1, "retry_after": 1}


def test_starts_a_new_window_when_the_period_rolls_over(
    store: InMemoryCounterStore, clock: FrozenClock
) -> None:
    frequency = FrequencyFilter(store, clock, per_minute=2)
    hits(frequency, 2)

    clock.advance(59)
    verdict = frequency.inspect(Visitor("192.0.2.1"))
    assert verdict is not None
    assert verdict.context["retry_after"] == 1

    clock.advance(1)
    assert frequency.inspect(Visitor("192.0.2.1")) is None


@pytest.mark.parametrize(
    ("unit", "advance", "reason"),
    [
        pytest.param("per_second", 0, Reason.SECONDLY_LIMIT, id="second"),
        pytest.param("per_minute", 1, Reason.MINUTELY_LIMIT, id="minute"),
        pytest.param("per_hour", 60, Reason.HOURLY_LIMIT, id="hour"),
        pytest.param("per_day", 3600, Reason.DAILY_LIMIT, id="day"),
    ],
)
def test_uses_the_reason_of_the_window_that_tripped(
    store: InMemoryCounterStore, clock: FrozenClock, unit: str, advance: int, reason: Reason
) -> None:
    limits: dict[str, Any] = {"per_second": 100, "per_minute": 100, "per_hour": 100, "per_day": 100}
    limits[unit] = 2
    frequency = FrequencyFilter(store, clock, **limits)

    for _ in range(2):
        assert frequency.inspect(Visitor("192.0.2.1")) is None
        clock.advance(advance)

    verdict = frequency.inspect(Visitor("192.0.2.1"))
    assert verdict is not None
    assert verdict.reason is reason


def test_keeps_counting_every_window_while_a_client_is_over_a_limit(
    store: InMemoryCounterStore, clock: FrozenClock
) -> None:
    frequency = FrequencyFilter(store, clock, per_second=1, per_day=5)

    for _ in range(4):
        hits(frequency, 2)
        clock.advance(1)

    # 8 requests today: the day limit trips even though this second is fresh.
    verdict = frequency.inspect(Visitor("192.0.2.1"))
    assert verdict is not None
    assert verdict.reason is Reason.DAILY_LIMIT


def test_reports_the_tripped_window_that_blocks_the_client_longest(
    store: InMemoryCounterStore, clock: FrozenClock
) -> None:
    frequency = FrequencyFilter(store, clock, per_second=1, per_minute=100, per_day=2)
    hits(frequency, 2)

    # Ten seconds later, the second request of that second is over both the second
    # and the day limit.
    clock.advance(10)
    hits(frequency, 1)
    verdict = frequency.inspect(Visitor("192.0.2.1"))

    assert verdict is not None
    assert verdict.reason is Reason.DAILY_LIMIT
    assert verdict.context == {"limit": 2, "period": 86400, "retry_after": 86390}


def test_counts_each_client_separately(store: InMemoryCounterStore, clock: FrozenClock) -> None:
    frequency = FrequencyFilter(store, clock, per_second=1)

    assert frequency.inspect(Visitor("192.0.2.1")) is None
    assert frequency.inspect(Visitor("192.0.2.2")) is None
    assert frequency.inspect(Visitor("192.0.2.1")) is not None


def test_counts_an_ipv6_64_as_one_client_by_default(
    store: InMemoryCounterStore, clock: FrozenClock
) -> None:
    frequency = FrequencyFilter(store, clock, per_second=1)
    per_address = FrequencyFilter(InMemoryCounterStore(clock), clock, per_second=1, ipv6_prefix=128)

    assert frequency.inspect(Visitor("2001:db8:1:2::a")) is None
    second = frequency.inspect(Visitor("2001:db8:1:2::b"))
    assert second is not None
    assert second.reason is Reason.SECONDLY_LIMIT
    assert per_address.inspect(Visitor("2001:db8:1:2::a")) is None
    assert per_address.inspect(Visitor("2001:db8:1:2::b")) is None


def test_does_nothing_when_every_limit_is_off(
    store: InMemoryCounterStore, clock: FrozenClock
) -> None:
    assert all(verdict is None for verdict in hits(FrequencyFilter(store, clock), 100))


def test_rejects_limits_below_one(store: InMemoryCounterStore, clock: FrozenClock) -> None:
    with pytest.raises(ValueError, match="at least 1 or None, 0 given"):
        FrequencyFilter(store, clock, per_hour=0)


@pytest.mark.parametrize("prefix", [0, 129])
def test_rejects_an_ipv6_prefix_outside_1_to_128(
    store: InMemoryCounterStore, clock: FrozenClock, prefix: int
) -> None:
    with pytest.raises(ValueError, match="prefix"):
        FrequencyFilter(store, clock, per_second=1, ipv6_prefix=prefix)


def test_starts_every_window_of_the_client_over_when_reset(
    store: InMemoryCounterStore, clock: FrozenClock
) -> None:
    frequency = FrequencyFilter(store, clock, per_second=2, per_minute=3)
    hits(frequency, 3)
    hits(frequency, 1, "192.0.2.2")

    frequency.reset(Visitor("192.0.2.1"))
    after = hits(frequency, 3)

    assert after[:2] == [None, None]
    assert after[2] is not None
    assert after[2].action is Action.CHALLENGE
    assert store.get("shieldon:frequency:1:1728000000:192.0.2.2") == 1
    assert store.get("shieldon:frequency:60:28800000:192.0.2.2") == 1
