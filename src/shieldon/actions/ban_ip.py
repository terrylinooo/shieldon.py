"""An administrator bans an IP address."""

from typing import Final, final

from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.clock import Clock
from shieldon.contracts.event_dispatcher import EventDispatcherInterface
from shieldon.contracts.rule_repository import RuleRepository
from shieldon.enums.reason import Reason
from shieldon.events.ip_banned import IpBanned
from shieldon.rules.rule import Rule


@final
class BanIp:
    """An administrator bans an IP address (2.x: the panel's "ban" button).

    The visitor is refused, not challenged: a CAPTCHA cannot lift a manual
    ban. Without ``seconds`` the ban is permanent. The ban replaces any rule
    the address had, an allow included.
    """

    # A hundred years: longer is a permanent ban, so leave the seconds out.
    MAX_SECONDS: Final = 3_153_600_000

    def __init__(
        self,
        rules: RuleRepository,
        clock: Clock,
        events: EventDispatcherInterface | None = None,
    ) -> None:
        self._rules = rules
        self._clock = clock
        self._events = events

    def __call__(self, ip: str, seconds: int | None = None) -> Rule:
        """Ban ``ip`` for ``seconds`` (None for good) and return the stored rule.

        Raise ValueError when the IP is not valid or ``seconds`` is not between
        one and MAX_SECONDS.
        """
        if seconds is not None and (seconds < 1 or seconds > self.MAX_SECONDS):
            msg = (
                f"A ban must last between 1 and {self.MAX_SECONDS} seconds (leave the duration "
                f"out for a permanent ban), {seconds} given."
            )
            raise ValueError(msg)

        now = self._clock.now()
        expires = None if seconds is None else Timestamp.at(Timestamp.of(now) + seconds)
        rule = Rule.deny(ip, Reason.MANUAL_BAN, now, expires)

        self._rules.save(rule)

        if self._events is not None:
            self._events.dispatch(IpBanned(rule, manual=True))

        return rule
