"""What AlertThrottle.hit() allows."""

from dataclasses import dataclass
from typing import final

from shieldon.alerts.suppressed import Suppressed


@final
@dataclass(frozen=True, slots=True)
class ThrottleDecision:
    """What ``AlertThrottle.hit()`` allows.

    Whether to send this alert, and the summary of earlier windows to send
    first, if one is due.
    """

    send: bool
    summary: Suppressed | None = None
