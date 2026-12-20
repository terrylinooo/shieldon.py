"""An administrator lifts the ban of an IP address."""

from typing import final

from shieldon.contracts.event_dispatcher import EventDispatcherInterface
from shieldon.contracts.rule_repository import RuleRepository
from shieldon.enums.rule_type import RuleType
from shieldon.events.ip_unbanned import IpUnbanned
from shieldon.net.ip_address import IpAddress
from shieldon.rules.rule import Rule


@final
class UnbanIp:
    """An administrator lifts the ban of an IP address, permanent or temporary, manual or automatic.

    An allow rule is not a ban and is left alone. The filters may still
    challenge the address for what they counted; ResetCounters starts those
    counts over.
    """

    __slots__ = ("_events", "_rules")

    def __init__(
        self, rules: RuleRepository, events: EventDispatcherInterface | None = None
    ) -> None:
        self._rules = rules
        self._events = events

    def __call__(self, ip: str) -> Rule | None:
        """The ban that was lifted, or None when the address had none.

        Raises ValueError when the IP is not valid.
        """
        canonical = IpAddress.canonical(ip)
        if canonical is None:
            msg = f'"{ip}" is not a valid IP address.'
            raise ValueError(msg)

        rule = self._rules.find(canonical)

        if (
            rule is None
            or rule.type is RuleType.ALLOW
            or not self._rules.delete(canonical, RuleType.DENY, RuleType.TEMPORARY_DENY)
        ):
            return None

        if self._events is not None:
            self._events.dispatch(IpUnbanned(rule))

        return rule
