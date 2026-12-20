"""Sends alerts to a Discord webhook."""

import re
from typing import Final, TypedDict, final

from shieldon.alerts.alert import Alert
from shieldon.alerts.secret import Secret
from shieldon.alerts.truncate import Truncate
from shieldon.alerts.webhook_url import WebhookUrl
from shieldon.contracts.webhook_poster import WebhookPoster

# PCRE's \s without /u is ASCII whitespace: re.ASCII.
_LINK: Final = re.compile(r"(https?://[^\s<>]+)", re.IGNORECASE | re.ASCII)
_MARKDOWN: Final = re.compile(r"([\\*_~`|<>\[\]])")
_LINE_MARK: Final = re.compile(r"^([ \t]*)([#+-])", re.MULTILINE)
_LIST_NUMBER: Final = re.compile(r"^([ \t]*[0-9]+)\.", re.MULTILINE)
# A cut right after an escaping backslash would leave it escaping the "…".
_CUT_ESCAPE: Final = re.compile(r"(?<!\\)((?:\\\\)*)\\…$")


@final
class AllowedMentions(TypedDict):
    parse: list[str]


@final
class DiscordPayload(TypedDict):
    """The webhook's JSON body."""

    content: str
    allowed_mentions: AllowedMentions
    flags: int


@final
class DiscordWebhookSender:
    """Sends alerts to a Discord webhook.

    The message pings no one and shows no link previews, whatever its text
    says.
    """

    # Discord refuses longer messages.
    MAX_LENGTH: Final = 2000
    # The longest subject, cut before it is set in bold, so a cut of the
    # whole message never takes its closing "**".
    SUBJECT_LENGTH: Final = 256
    # The message flag SUPPRESS_EMBEDS: no previews of the links in it.
    SUPPRESS_EMBEDS: Final = 4

    __slots__ = ("_poster", "_url")

    def __init__(self, poster: WebhookPoster, url: str) -> None:
        """``url``: the webhook URL, https://discord.com/api/webhooks/...; a secret.

        Raise InvalidAlertSetting when it is not an https URL; the message
        leaves the URL out.
        """
        WebhookUrl.assert_https("The Discord webhook URL", "discord_webhook_url", url)
        self._poster = poster
        self._url = Secret(url)

    def __repr__(self) -> str:
        return f"DiscordWebhookSender(url={self._url!r})"

    def send(self, alert: Alert) -> None:
        self._poster.post("Discord", self._url.reveal(), self.payload(alert))

    @staticmethod
    def payload(alert: Alert) -> DiscordPayload:
        """The webhook's JSON body."""
        subject = Truncate.to(alert.subject, DiscordWebhookSender.SUBJECT_LENGTH)
        lines = [f"**{_escape(subject)}**", _escape(alert.intro)]
        lines.extend(_escape(line) for line in alert.detail_lines())

        content = _CUT_ESCAPE.sub(
            r"\1…", Truncate.to("\n".join(lines), DiscordWebhookSender.MAX_LENGTH)
        )

        return {
            "content": content,
            "allowed_mentions": {"parse": []},
            "flags": DiscordWebhookSender.SUPPRESS_EMBEDS,
        }


def _escape(text: str) -> str:
    """Escape what Discord reads as Markdown.

    These characters as Markdown, "<" as the start of a mention or
    timestamp tag, and "#", "-", "+" and "1." at the start of a line as a
    heading or a list.

    A link (a site's URL in its name, say) is left as it is: Discord links
    it before it reads Markdown, so a backslash in it would end up in the
    link. It shows no preview (SUPPRESS_EMBEDS), and pings no one
    (allowed_mentions), whatever it holds.
    """
    parts = _LINK.split(text)

    # The odd parts are the links.
    text = "".join(
        part if index % 2 else _MARKDOWN.sub(r"\\\1", part) for index, part in enumerate(parts)
    )

    # A digit is no Markdown escape, so "1." becomes "1\.".
    return _LIST_NUMBER.sub(r"\1\\.", _LINE_MARK.sub(r"\1\\\2", text))
