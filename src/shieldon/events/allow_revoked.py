"""Dispatched when an administrator takes back an allow (RevokeAllow)."""

from dataclasses import dataclass
from typing import final

from shieldon.rules.rule import Rule


@final
@dataclass(frozen=True, slots=True)
class AllowRevoked:
    """Dispatched when an administrator takes back an allow (RevokeAllow).

    - ``rule``: The allow that was deleted.
    """

    rule: Rule
