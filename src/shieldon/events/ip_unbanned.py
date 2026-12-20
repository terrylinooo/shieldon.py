"""Dispatched when an administrator lifts a ban (UnbanIp)."""

from dataclasses import dataclass
from typing import final

from shieldon.rules.rule import Rule


@final
@dataclass(frozen=True, slots=True)
class IpUnbanned:
    """Dispatched when an administrator lifts a ban (UnbanIp).

    - ``rule``: The ban that was deleted.
    """

    rule: Rule
