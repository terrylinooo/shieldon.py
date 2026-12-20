"""Alerts of one kind that AlertThrottle held back."""

from dataclasses import dataclass
from datetime import datetime
from typing import final

from shieldon.enums.alert_kind import AlertKind


@final
@dataclass(frozen=True, slots=True)
class Suppressed:
    """Alerts of one kind that AlertThrottle held back.

    From the start of the first window that held one back to the end of the
    last.

    - ``count``: how many were held back, at least one.
    - ``from_``: when the first of the windows opened (PHP's ``$from``;
      ``from`` is a keyword).
    - ``until``: when the last of them closed.
    """

    kind: AlertKind
    count: int
    from_: datetime
    until: datetime

    def __post_init__(self) -> None:
        """Raise ValueError for a count below one."""
        if self.count < 1:
            msg = f"A summary counts at least one alert held back, {self.count} given."
            raise ValueError(msg)
