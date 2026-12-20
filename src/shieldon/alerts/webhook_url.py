"""Checks the URLs the senders are given, without quoting them."""

from typing import final
from urllib.parse import urlsplit

from shieldon import _php
from shieldon.alerts.invalid_alert_setting import InvalidAlertSetting


@final
class WebhookUrl:
    """Checks the URLs the senders are given, without quoting them.

    Internal to Shieldon: not covered by semantic versioning.
    """

    @staticmethod
    def assert_https(what: str, key: str, url: str) -> None:
        """Raise InvalidAlertSetting unless ``url`` is an https URL with a host and no credentials.

        ``what`` names the URL for the message ("The Slack webhook URL") and
        ``key`` the setting it comes from (``InvalidAlertSetting.key``). A
        user name or password (https://user:pass@host/) is refused: the
        sender's ``repr()`` would not show it, but an error would not redact
        it either. The message leaves the URL out.
        """
        try:
            parts = urlsplit(url)
            # The port is parsed lazily; PHP's parse_url() refuses a bad one.
            _ = parts.port
            host = parts.hostname
        except ValueError:
            host = None
            parts = None

        if parts is None or _php.lower(parts.scheme) != "https" or not host:
            msg = f"{what} must be an https URL."
            raise InvalidAlertSetting(msg, key)

        if parts.username is not None or parts.password is not None:
            msg = (
                f"{what} must not carry a user name or password;"
                " put the credentials in the HTTP client instead."
            )
            raise InvalidAlertSetting(msg, key)
