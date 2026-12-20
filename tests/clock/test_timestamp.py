from datetime import UTC, datetime, timedelta, timezone

import pytest

from shieldon.clock.timestamp import Timestamp


def test_builds_whole_second_utc_times() -> None:
    assert Timestamp.at(0) == datetime(1970, 1, 1, tzinfo=UTC)
    assert Timestamp.at(-1) == datetime(1969, 12, 31, 23, 59, 59, tzinfo=UTC)
    assert Timestamp.nullable(None) is None
    assert Timestamp.nullable(60) == Timestamp.at(60)


def test_truncates_to_the_second_in_utc() -> None:
    local = datetime(2026, 1, 1, 10, 0, 0, 750_000, tzinfo=timezone(timedelta(hours=8)))

    assert Timestamp.truncate(local) == datetime(2026, 1, 1, 2, tzinfo=UTC)
    assert Timestamp.truncate(local).tzinfo is UTC


def test_rounds_down_as_php_get_timestamp_does() -> None:
    before_epoch = datetime(1969, 12, 31, 23, 59, 59, 500_000, tzinfo=UTC)

    assert Timestamp.of(before_epoch) == -1
    assert Timestamp.of(Timestamp.at(1_234_567_890)) == 1_234_567_890


def test_refuses_a_naive_datetime() -> None:
    with pytest.raises(ValueError, match="naive datetime"):
        Timestamp.of(datetime(2026, 1, 1))


def test_refuses_a_bool_as_php_strict_types_do() -> None:
    with pytest.raises(TypeError, match="bool given"):
        Timestamp.at(True)
    with pytest.raises(TypeError, match="bool given"):
        Timestamp.nullable(False)
