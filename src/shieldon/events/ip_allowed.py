"""Dispatched when an administrator allows an IP address (AllowIp)."""

from dataclasses import dataclass
from typing import final

from shieldon.rules.rule import Rule


@final
@dataclass(frozen=True, slots=True)
class IpAllowed:
    """Dispatched when an administrator allows an IP address (AllowIp).

    - ``rule``: The allow as stored.
    """

    rule: Rule
