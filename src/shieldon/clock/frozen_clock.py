"""A clock that only moves when told to."""

from datetime import UTC, datetime, timedelta
from typing import final

from shieldon.clock.timestamp import Timestamp, reject_bool


@final
class FrozenClock:
    """A clock that only moves when told to. Meant for tests.

    Times are kept in UTC; a naive datetime raises ValueError.
    """

    def __init__(self, now: datetime | int = 0) -> None:
        self._now = _time(now)

    def now(self) -> datetime:
        return self._now

    def set(self, now: datetime | int) -> None:
        self._now = _time(now)

    def advance(self, seconds: int) -> None:
        reject_bool(seconds)
        self._now += timedelta(seconds=seconds)


def _time(now: datetime | int) -> datetime:
    if isinstance(now, int):
        return Timestamp.at(now)
    Timestamp.of(now)  # refuses a naive datetime
    return now.astimezone(UTC)
