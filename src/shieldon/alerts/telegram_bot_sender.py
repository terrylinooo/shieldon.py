"""Sends alerts to a Telegram chat through a bot."""

import re
from typing import Final, TypedDict, final

from shieldon.alerts.alert import Alert
from shieldon.alerts.invalid_alert_setting import InvalidAlertSetting
from shieldon.alerts.secret import Secret
from shieldon.alerts.truncate import Truncate
from shieldon.alerts.webhook_url import WebhookUrl
from shieldon.contracts.webhook_poster import WebhookPoster

_TOKEN: Final = re.compile(r"[0-9]+:[A-Za-z0-9_-]+")
# Usernames have at least five characters.
_CHAT_ID: Final = re.compile(r"-?[0-9]+|@[A-Za-z][A-Za-z0-9_]{4,}")


@final
class LinkPreviewOptions(TypedDict):
    is_disabled: bool


@final
class TelegramPayload(TypedDict):
    """The sendMessage JSON body."""

    chat_id: str
    text: str
    link_preview_options: LinkPreviewOptions


@final
class TelegramBotSender:
    """Sends alerts to a Telegram chat through a bot, as plain text.

    Create the bot with @BotFather, add it to the chat (or start a private
    chat with it), and give its token and the chat's id.

    Unlike Discord, Telegram has no switch to keep a message from pinging:
    an "@username" in the text (in your site's name or your own messages;
    the rest is IP addresses, times and Core's words) notifies that member
    of the chat. Leave "@" out of them if that matters to you.
    """

    # Telegram refuses longer messages, counted in UTF-16 code units.
    MAX_LENGTH: Final = 4096
    API: Final = "https://api.telegram.org"

    __slots__ = ("_api_base", "_chat_id", "_poster", "_token")

    def __init__(
        self, poster: WebhookPoster, token: str, chat_id: str, api_base: str = API
    ) -> None:
        """Raise InvalidAlertSetting when the token, the chat id or the API URL is malformed.

        - ``token``: the bot token, "123456:ABC..."; a secret, left out of
          the message.
        - ``chat_id``: the chat's numeric id ("-100..." for groups and
          channels) or a public channel's "@name".
        - ``api_base``: the Bot API server: Telegram's, or your own
          (telegram-bot-api) or a proxy, over https.
        """
        if _TOKEN.fullmatch(token) is None:
            msg = 'The Telegram bot token must look like "123456:ABC-DEF...".'
            raise InvalidAlertSetting(msg, "telegram_bot_token")

        if _CHAT_ID.fullmatch(chat_id) is None:
            msg = 'The Telegram chat id must be a number or a public channel\'s "@name".'
            raise InvalidAlertSetting(msg, "telegram_chat_id")

        WebhookUrl.assert_https("The Telegram Bot API URL", "telegram_api_base", api_base)
        self._poster = poster
        self._token = Secret(token)
        self._chat_id = chat_id
        self._api_base = api_base.rstrip("/")

    def __repr__(self) -> str:
        return (
            f"TelegramBotSender(token={self._token!r}, chat_id={self._chat_id!r},"
            f" api_base={self._api_base!r})"
        )

    def send(self, alert: Alert) -> None:
        self._poster.post(
            "Telegram",
            f"{self._api_base}/bot{self._token.reveal()}/sendMessage",
            self.payload(alert, self._chat_id),
        )

    @staticmethod
    def payload(alert: Alert, chat_id: str) -> TelegramPayload:
        """The sendMessage JSON body, for the chat ``chat_id``.

        Previews are turned off with link_preview_options (Bot API 7.0 and
        later). The older disable_web_page_preview is not sent alongside it:
        a server that predates 7.0 ignores the field it does not know and
        shows previews, which is harmless, while sending both depends on how
        each server treats the deprecated one.
        """
        return {
            "chat_id": chat_id,
            "text": Truncate.to(alert.text(), TelegramBotSender.MAX_LENGTH, utf16=True),
            "link_preview_options": {"is_disabled": True},
        }
