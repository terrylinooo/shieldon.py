"""An alert setting is malformed."""

from typing import final


@final
class InvalidAlertSetting(ValueError):
    """An alert setting is malformed.

    A sender's webhook URL, bot token or chat id, a channel's name, the
    kinds SendBanAlerts alerts about, AlertComposer's time zone, or
    AlertThrottle's window, lookback or scope.

    The message says which setting is wrong and never quotes a secret, so it
    is safe to log and to show. ``key`` names the setting at fault, so a
    check can point at it without reading the message: the key
    ``AlertChannels.from_settings()`` reads ("slack_webhook_url",
    "telegram_bot_token", ...) for a sender's setting, the constructor's
    argument ("window", "lookback", "scope", "timezone", "kinds") otherwise,
    and None for a channel's name, which is no setting.
    """

    def __init__(self, message: str, key: str | None = None) -> None:
        super().__init__(message)
        self.key = key
