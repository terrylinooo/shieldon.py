"""Words the alerts about the firewall's bans."""

from datetime import datetime
from typing import Protocol

from shieldon.alerts.alert import Alert
from shieldon.alerts.suppressed import Suppressed
from shieldon.events.ban_escalated import BanEscalated
from shieldon.events.ip_banned import IpBanned


class AlertWriter(Protocol):
    """Words the alerts about the firewall's bans.

    Core ships ``AlertComposer``, in English unless you pass it your own
    messages; implement this to word them some other way entirely.

    Each kind of event has its own method, so alerts about other events (a
    flood of blocked visitors, say) will come as new methods, added in a
    major release or with a default in a base class, rather than by
    widening ``for_ban()``, whose events stay the two kinds of ban.
    """

    def for_ban(self, event: IpBanned | BanEscalated) -> Alert:
        """The alert about one ban: a new one (IpBanned) or one made permanent (BanEscalated)."""

    def summary(self, suppressed: Suppressed) -> Alert:
        """The summary of the alerts of one kind ``AlertThrottle`` held back."""

    def test(self, now: datetime) -> Alert:
        """A message to check that a channel works; its kind is None."""
