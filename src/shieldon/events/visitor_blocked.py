"""Dispatched when a visitor receives any verdict other than allow."""

from dataclasses import dataclass
from datetime import datetime
from typing import final

from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor


@final
@dataclass(frozen=True, slots=True)
class VisitorBlocked:
    """Dispatched when a visitor receives any verdict other than allow.

    Listeners that log it should keep ``occurred_at``: a queued listener
    runs later than the request it records.
    """

    visitor: Visitor
    verdict: Verdict
    occurred_at: datetime
