"""Dispatched when a visitor solves a challenge's CAPTCHA."""

from dataclasses import dataclass
from typing import final

from shieldon.inspection.visitor import Visitor


@final
@dataclass(frozen=True, slots=True)
class CaptchaPassed:
    """Dispatched when a visitor solves a challenge's CAPTCHA.

    - ``ban_lifted``: Whether a temporary ban of the visitor was deleted.
    """

    visitor: Visitor
    ban_lifted: bool
