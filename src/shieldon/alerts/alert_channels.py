"""The channels an alert goes to, by name."""

import re
from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Final, Self, final

from shieldon import _php
from shieldon.alerts.alert import Alert
from shieldon.alerts.alert_log import AlertLog, Report
from shieldon.alerts.discord_webhook_sender import DiscordWebhookSender
from shieldon.alerts.invalid_alert_setting import InvalidAlertSetting
from shieldon.alerts.slack_webhook_sender import SlackWebhookSender
from shieldon.alerts.telegram_bot_sender import TelegramBotSender
from shieldon.contracts.alert_sender import AlertSender
from shieldon.contracts.webhook_poster import WebhookPoster

# A string PHP turns into an integer array key: a decimal integer written
# without a sign "+", leading zeros or "-0", within PHP_INT_MIN..PHP_INT_MAX.
_INTEGER_KEY: Final = re.compile(r"0|-?[1-9][0-9]*")
_INT_MIN: Final = -(2**63)
_INT_MAX: Final = 2**63 - 1


@final
class AlertChannels:
    """The channels an alert goes to, by name.

    A channel that fails does not keep the alert from the others.

    A name may be any string but an empty one, one that starts with "@" or
    a number: ``SendBanAlerts`` reports its own failures as "@throttle" and
    "@writer", so a channel must never be mistaken for them, and PHP keys a
    numeric name such as "123" by the integer, so the PHP port refuses it;
    this one does too, so one configuration works on both.
    """

    __slots__ = ("_senders",)

    def __init__(self, senders: Mapping[str, AlertSender]) -> None:
        """``senders`` keyed by a name of your choice, such as "slack".

        Raise InvalidAlertSetting when a name is empty, a number or starts
        with "@".
        """
        for name in senders:
            _assert_name(name)

        self._senders: Mapping[str, AlertSender] = MappingProxyType(dict(senders))

    @classmethod
    def from_settings(
        cls,
        poster: WebhookPoster,
        settings: Mapping[str, str | None],
        report: Report | None = None,
    ) -> Self:
        """The built-in channels, from settings as from a configuration file or the environment.

        - "slack_webhook_url": the "slack" channel;
        - "discord_webhook_url": the "discord" channel;
        - "telegram_bot_token" and "telegram_chat_id", both needed, with
          "telegram_api_base" for your own Bot API server: the "telegram"
          channel.

        A channel whose settings are empty or missing is left out, quietly;
        one that is set but malformed, or a Telegram channel with only one
        of its two settings, is left out and reported as ``build()`` does.
        Other keys are ignored.
        """

        def setting(key: str) -> str:
            value = settings.get(key)
            return _php.trim(value) if isinstance(value, str) else ""

        slack = setting("slack_webhook_url")
        discord = setting("discord_webhook_url")
        token = setting("telegram_bot_token")
        chat_id = setting("telegram_chat_id")
        api_base = setting("telegram_api_base")
        factories: dict[str, Callable[[], AlertSender]] = {}

        if slack:
            factories["slack"] = lambda: SlackWebhookSender(poster, slack)

        if discord:
            factories["discord"] = lambda: DiscordWebhookSender(poster, discord)

        if token or chat_id:

            def telegram() -> AlertSender:
                if not token or not chat_id:
                    msg = "The Telegram channel needs both telegram_bot_token and telegram_chat_id."
                    raise InvalidAlertSetting(
                        msg, "telegram_chat_id" if token else "telegram_bot_token"
                    )

                return TelegramBotSender(poster, token, chat_id, api_base or TelegramBotSender.API)

            factories["telegram"] = telegram

        return cls.build(factories, report)

    @classmethod
    def build(
        cls,
        factories: Mapping[str, Callable[[], AlertSender]],
        report: Report | None = None,
    ) -> Self:
        """The channels whose senders could be built, leaving out the others.

        The senders' constructors refuse a malformed URL, token or chat id.
        Built here, such a setting, or a reserved name, costs its own
        channel, not the request: what was raised goes to ``report`` with
        the channel's name, or to the ``shieldon.alerts`` logger without
        it, and the other channels are kept.
        """
        senders: dict[str, AlertSender] = {}

        for key, factory in factories.items():
            name = str(key)

            try:
                _assert_name(key)
                senders[name] = factory()
            except Exception as e:
                AlertLog.report(report, e, name, f'set up the alert channel "{name}"')

        return cls(senders)

    def names(self) -> list[str]:
        return list(self._senders)

    def is_empty(self) -> bool:
        return not self._senders

    def send(self, alert: Alert) -> dict[str, Exception | None]:
        """Send ``alert`` through every channel and say how each went, by the channel's name.

        None when it was delivered, otherwise what was raised (``AlertFailed``
        for the built-in senders).
        """
        results: dict[str, Exception | None] = {}

        for name, sender in self._senders.items():
            try:
                sender.send(alert)
                results[name] = None
            except Exception as e:
                results[name] = e

        return results


def _assert_name(name: object) -> None:
    """Raise InvalidAlertSetting when ``name`` is empty, a number or reserved."""
    if (
        not isinstance(name, str)
        or name == ""
        or name.startswith("@")
        or (_INTEGER_KEY.fullmatch(name) is not None and _INT_MIN <= int(name) <= _INT_MAX)
    ):
        msg = (
            'An alert channel\'s name must not be empty, a number or start with "@",'
            " which SendBanAlerts keeps for its own reports."
        )
        raise InvalidAlertSetting(msg)
