"""The real time."""

from datetime import UTC, datetime
from typing import final


@final
class SystemClock:
    """The real time, in UTC."""

    def now(self) -> datetime:
        return datetime.now(UTC)
