"""How many log entries fell in the 24 hours from a moment."""

from dataclasses import dataclass
from datetime import datetime
from typing import final


@final
@dataclass(frozen=True, slots=True)
class DailyCount:
    """How many log entries fell in the 24 hours from ``since``."""

    since: datetime
    count: int
