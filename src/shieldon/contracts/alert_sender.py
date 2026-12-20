"""Delivers an alert to administrators through one channel."""

from typing import Protocol

from shieldon.alerts.alert import Alert


class AlertSender(Protocol):
    """Delivers an alert to administrators through one channel.

    A Slack or Discord webhook, a Telegram chat, or anything of your own.
    Core ships senders for Slack, Discord and Telegram on any
    ``WebhookPoster``. A sender runs while the request that caused the
    alert waits, so it bounds its work with a short timeout. Channel secrets
    (webhook URLs, bot tokens) never appear in what it raises.
    """

    def send(self, alert: Alert) -> None:
        """Deliver ``alert``.

        Raise ``AlertFailed`` when the channel could not be reached or
        refused it.
        """
