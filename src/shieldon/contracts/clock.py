"""The source of the current time for everything time-based in Shieldon."""

from datetime import datetime
from typing import Protocol


class Clock(Protocol):
    """The source of the current time (PSR-20's ClockInterface).

    ``now()`` returns a timezone-aware datetime. Tests use
    ``shieldon.clock.frozen_clock.FrozenClock``.
    """

    def now(self) -> datetime: ...
