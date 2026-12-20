"""An administrator takes back the allow of an IP address."""

from typing import final

from shieldon.contracts.event_dispatcher import EventDispatcherInterface
from shieldon.contracts.rule_repository import RuleRepository
from shieldon.enums.rule_type import RuleType
from shieldon.events.allow_revoked import AllowRevoked
from shieldon.net.ip_address import IpAddress
from shieldon.rules.rule import Rule


@final
class RevokeAllow:
    """An administrator takes back the allow of an IP address.

    The address goes through every stage again. The counterpart of UnbanIp:
    a ban is not an allow and is left alone.
    """

    __slots__ = ("_events", "_rules")

    def __init__(
        self, rules: RuleRepository, events: EventDispatcherInterface | None = None
    ) -> None:
        self._rules = rules
        self._events = events

    def __call__(self, ip: str) -> Rule | None:
        """The allow that was deleted, or None when the address had none.

        Raises ValueError when the IP is not valid.
        """
        canonical = IpAddress.canonical(ip)
        if canonical is None:
            msg = f'"{ip}" is not a valid IP address.'
            raise ValueError(msg)

        rule = self._rules.find(canonical)

        if (
            rule is None
            or rule.type is not RuleType.ALLOW
            or not self._rules.delete(canonical, RuleType.ALLOW)
        ):
            return None

        if self._events is not None:
            self._events.dispatch(AllowRevoked(rule))

        return rule
