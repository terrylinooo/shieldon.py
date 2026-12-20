"""Dispatched when a ban is stored."""

from dataclasses import dataclass
from typing import final

from shieldon.rules.rule import Rule


@final
@dataclass(frozen=True, slots=True)
class IpBanned:
    """Dispatched when a ban is stored.

    By an administrator (BanIp), or automatically, through the Firewall, when
    a challenged visitor is banned for a while (TemporaryBans) or a stage asked
    for a ban (RequestedBans: the honeypot; ``Rule.reason`` says which).

    - ``rule``: The ban as stored.
    - ``manual``: Whether an administrator banned the address.
    """

    rule: Rule
    manual: bool
