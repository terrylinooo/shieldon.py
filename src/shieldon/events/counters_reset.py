"""Dispatched when an administrator starts the filter counts of an address over"""

from dataclasses import dataclass
from typing import final


@final
@dataclass(frozen=True, slots=True)
class CountersReset:
    """Dispatched when an administrator starts the filter counts of an address over
    (ResetCounters).
    """

    ip: str
