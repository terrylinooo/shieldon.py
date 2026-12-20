"""The dashboard's figures at one moment."""

from dataclasses import dataclass
from datetime import datetime
from typing import final

from shieldon.queries.daily_count import DailyCount


@final
@dataclass(frozen=True, slots=True)
class DashboardStats:
    """The dashboard's figures at one moment; see Dashboard.

    - ``days``: how many days ``period`` and ``daily`` cover.
    - ``rules``: active rules by RuleType value.
    - ``last_day``: logged entries of the last 24 hours by Action value.
    - ``period``: logged entries of the last ``days`` days by Action value.
    - ``daily``: logged entries per 24 hours, oldest first.
    """

    generated_at: datetime
    days: int
    rules: dict[str, int]
    last_day: dict[str, int]
    period: dict[str, int]
    daily: tuple[DailyCount, ...]
