"""Dispatched after a clean-up (PruneExpired)."""

from dataclasses import dataclass
from typing import final


@final
@dataclass(frozen=True, slots=True)
class ExpiredPruned:
    """Dispatched after a clean-up (PruneExpired).

    - ``rules``: Expired rules deleted.
    - ``logs``: Log entries deleted for being older than the retention.
    """

    rules: int
    logs: int
