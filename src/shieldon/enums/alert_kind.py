"""Which kind of ban an alert to administrators is about."""

from enum import StrEnum
from typing import Self

from shieldon.enums.reason import Reason
from shieldon.enums.rule_type import RuleType
from shieldon.events.ban_escalated import BanEscalated
from shieldon.events.ip_banned import IpBanned


class AlertKind(StrEnum):
    """Which kind of ban an alert to administrators is about.

    A test alert, or a message of your own, has no kind (``Alert.kind`` is
    None). The values double as the event names the framework integrations
    use in their configuration, so one list of names serves every platform.
    """

    # A temporarily banned visitor kept sending requests; the ban became permanent.
    BAN_ESCALATED = "ban_escalated"
    # A visitor tripped a filter and is banned for a while.
    TEMPORARY_BAN = "temporary_ban"
    # An administrator banned an address.
    MANUAL_BAN = "manual_ban"
    # A client requested a decoy URL of the honeypot and is banned.
    HONEYPOT_BAN = "honeypot_ban"
    # A client kept requesting paths vulnerability scanners try and is banned.
    # Apart from honeypot_ban: such probes are the internet's background
    # noise, far more frequent than a decoy URL's hit, so a site may want the
    # one alert without the other.
    PROBE_BAN = "probe_ban"
    # Another stage (an app's) asked for a ban with its deny (RequestedBans).
    STAGE_BAN = "stage_ban"

    @classmethod
    def from_event(cls, event: IpBanned | BanEscalated) -> Self:
        """The kind of alert a ban event calls for."""
        if isinstance(event, BanEscalated):
            return cls.BAN_ESCALATED
        if event.manual:
            return cls.MANUAL_BAN
        # Without an administrator, only a stage's request stores a deny.
        if event.rule.type is RuleType.DENY:
            if event.rule.reason is Reason.HONEYPOT:
                return cls.HONEYPOT_BAN
            if event.rule.reason is Reason.SCAN_PROBE:
                return cls.PROBE_BAN
            return cls.STAGE_BAN
        return cls.TEMPORARY_BAN
