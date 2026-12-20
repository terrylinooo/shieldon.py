"""An administrator allows an IP address."""

from typing import Final, final

from shieldon.actions.ban_ip import BanIp
from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.clock import Clock
from shieldon.contracts.event_dispatcher import EventDispatcherInterface
from shieldon.contracts.rule_repository import RuleRepository
from shieldon.events.ip_allowed import IpAllowed
from shieldon.rules.rule import Rule


@final
class AllowIp:
    """An administrator allows an IP address (2.x: the panel's "allow" button).

    The visitor skips every stage after RuleListRule, the filters included.
    Without ``seconds`` the allow is permanent. It replaces any rule the
    address had, a ban included.
    """

    # A hundred years: longer is a permanent allow, so leave the seconds out.
    MAX_SECONDS: Final = BanIp.MAX_SECONDS

    __slots__ = ("_clock", "_events", "_rules")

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
        """Allow ``ip`` for ``seconds`` (None for good) and return the stored rule.

        Raises ValueError when the IP is not valid or ``seconds`` is not
        between one and MAX_SECONDS.
        """
        if seconds is not None and (seconds < 1 or seconds > self.MAX_SECONDS):
            msg = (
                f"An allow must last between 1 and {self.MAX_SECONDS} seconds (leave the "
                f"duration out for a permanent allow), {seconds} given."
            )
            raise ValueError(msg)

        now = self._clock.now()
        expires = None if seconds is None else Timestamp.at(Timestamp.of(now) + seconds)
        rule = Rule.allow(ip, now, expires)

        self._rules.save(rule)

        if self._events is not None:
            self._events.dispatch(IpAllowed(rule))

        return rule
