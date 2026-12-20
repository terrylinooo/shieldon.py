"""Dispatched when a temporary ban became permanent."""

from dataclasses import dataclass
from datetime import datetime
from typing import final

from shieldon.enums.reason import Reason
from shieldon.inspection.visitor import Visitor


@final
@dataclass(frozen=True, slots=True)
class BanEscalated:
    """Dispatched when a temporary ban became permanent.

    A temporarily banned visitor kept sending requests (2.x notified on this
    "failed attempts in a row" event). The address stays banned until an
    administrator lifts it.

    - ``reason``: Why the visitor was banned in the first place.
    - ``attempts``: The quick attempts that made the ban permanent.
    """

    visitor: Visitor
    reason: Reason
    attempts: int
    occurred_at: datetime
