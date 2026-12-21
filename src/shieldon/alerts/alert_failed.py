"""An alert channel could not be reached or refused the alert."""

import json
import re
from typing import Final, Self, final
from urllib.parse import urlsplit

from shieldon import _php
from shieldon.alerts.truncate import Truncate

_CONTROL: Final = re.compile(r"[\x00-\x1f\x7f]+")
_SEPARATORS: Final = re.compile(r"[/?&=:#]+")
_WORD: Final = re.compile(r"[A-Za-z]+")
# json_decode()'s default depth.
_JSON_DEPTH: Final = 512


def _refuse_constant(name: str) -> object:
    # PHP's json_decode() refuses NaN and Infinity.
    msg = f"{name} is not JSON."
    raise ValueError(msg)


@final
class AlertFailed(RuntimeError):
    """An alert channel could not be reached or refused the alert.

    The message names the channel and, when there is one, the HTTP status
    and the service's own explanation ("Bad Request: chat not found"). It
    never holds the webhook URL, the bot token or the client's own error,
    which may quote them, so it is safe to log and to show.

    ``channel`` is the service ("Slack"), not the name the channel has in
    ``AlertChannels`` ("ops"), which the report callable and the error log
    give alongside.
    """

    # The longest explanation kept from the service's answer.
    MAX_DETAIL: Final = 200

    def __init__(self, channel: str, message: str) -> None:
        """Build one with the named constructors, which word the message safely."""
        super().__init__(message)
        self._channel = channel

    def __reduce__(self) -> tuple[type["AlertFailed"], tuple[str, str]]:
        """Pickled with its channel, not from ``args`` (the message alone)."""
        return (AlertFailed, (self._channel, str(self)))

    @property
    def channel(self) -> str:
        """The service the alert was for ("Slack"); read-only, as in PHP."""
        return self._channel

    @classmethod
    def invalid_request(cls, channel: str) -> Self:
        return cls(
            channel,
            f"{channel}: the request could not be built; check the webhook URL or token.",
        )

    @classmethod
    def unreachable(cls, channel: str, cause: str = "") -> Self:
        """``cause``: what went wrong, in a few words free of secrets ("network error").

        Empty if unknown.
        """
        return cls(channel, f"{channel} could not be reached{f' ({cause})' if cause else ''}.")

    @classmethod
    def status(cls, channel: str, status: int, body: str = "", url: str = "") -> Self:
        """The service answered with ``status``.

        Its explanation is taken from ``body``: Telegram's "description" or
        Discord's "message" in JSON, or Slack's one-line plain text. Anything
        in it that looks like a part of ``url`` (the token, the webhook's
        secret path), which is a secret, is redacted.
        """
        detail = _detail(body, url)

        return cls(
            channel, f"{channel} answered with HTTP {status}{': ' + detail if detail else '.'}"
        )


def _decode(body: str) -> object:
    """``json_decode($body, true)``: the value, or None when PHP would refuse it."""
    try:
        data: object = json.loads(body, parse_constant=_refuse_constant)
    except (ValueError, RecursionError):
        return None

    return None if _php.nests_to(data, _JSON_DEPTH) else data


def _detail(body: str, url: str) -> str:
    data = _decode(body)
    text = ""

    if isinstance(data, dict):
        description, message = data.get("description"), data.get("message")
        text = (
            description
            if isinstance(description, str)
            else message
            if isinstance(message, str)
            else ""
        )
    # Plain text, as Slack answers ("invalid_token"); not an HTML error page.
    # A JSON list holds no explanation.
    elif not isinstance(data, list) and "<" not in body and "\n" not in _php.trim(body):
        text = body

    text = _php.trim(_CONTROL.sub(" ", text))

    if not text:
        return ""

    for secret in _secrets(url):
        text = text.replace(secret, "[redacted]")

    return Truncate.to(text, AlertFailed.MAX_DETAIL)


def _secrets(url: str) -> list[str]:
    """The URL and the parts of it that may be secret, longest first.

    Every piece of its path and query that is not a plain word, or is long.
    """
    if not url:
        return []

    try:
        parts = urlsplit(url)
        rest = f"{parts.path}?{parts.query}"
    except ValueError:
        rest = "?"

    secrets = [url]

    for piece in _SEPARATORS.split(rest):
        size = len(_php.utf8_bytes(piece))

        if size >= 20 or (size >= 6 and _WORD.fullmatch(piece) is None):
            secrets.append(piece)

    return sorted(secrets, key=lambda secret: len(_php.utf8_bytes(secret)), reverse=True)
