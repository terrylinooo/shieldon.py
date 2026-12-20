import time
from datetime import UTC, datetime, timedelta, timezone

import pytest

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.clock.system_clock import SystemClock
from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.clock import Clock


def test_stands_still_until_moved() -> None:
    clock = FrozenClock(1_000)

    assert Timestamp.of(clock.now()) == 1_000

    clock.advance(61)
    assert Timestamp.of(clock.now()) == 1_061

    clock.advance(-1)
    assert Timestamp.of(clock.now()) == 1_060

    clock.set(datetime.fromtimestamp(5000, UTC))
    assert Timestamp.of(clock.now()) == 5_000

    clock.set(42)
    assert Timestamp.of(clock.now()) == 42


def test_reads_the_system_time() -> None:
    now = Timestamp.of(SystemClock().now())

    assert int(time.time()) - 1 <= now <= int(time.time()) + 1


def test_keeps_times_in_utc_and_refuses_naive_ones() -> None:
    clock = FrozenClock(datetime(2026, 1, 1, 10, tzinfo=timezone(timedelta(hours=8))))

    assert clock.now() == datetime(2026, 1, 1, 2, tzinfo=UTC)
    assert clock.now().tzinfo is UTC

    with pytest.raises(ValueError, match="naive datetime"):
        FrozenClock(datetime(2026, 1, 1))


def test_both_clocks_are_clocks() -> None:
    clocks: list[Clock] = [FrozenClock(), SystemClock()]

    assert all(c.now().tzinfo is not None for c in clocks)


def test_refuses_a_bool_as_php_strict_types_do() -> None:
    with pytest.raises(TypeError, match="bool given"):
        FrozenClock(True)

    clock = FrozenClock(5)
    with pytest.raises(TypeError, match="bool given"):
        clock.set(False)
    with pytest.raises(TypeError, match="bool given"):
        clock.advance(True)
    assert clock.now() == Timestamp.at(5)
