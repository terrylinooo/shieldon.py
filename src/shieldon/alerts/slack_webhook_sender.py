"""Sends alerts to a Slack incoming webhook."""

import re
from typing import Final, NotRequired, TypedDict, final

from shieldon import _php
from shieldon.alerts.alert import Alert
from shieldon.alerts.secret import Secret
from shieldon.alerts.truncate import Truncate
from shieldon.alerts.webhook_url import WebhookUrl
from shieldon.contracts.webhook_poster import WebhookPoster

# A cut inside an entity ("&am…") would leave half of it.
_HALF_ENTITY: Final = re.compile(r"&[a-z]*…$")


@final
class SlackText(TypedDict):
    type: str
    text: str
    emoji: bool


@final
class SlackBlock(TypedDict):
    type: str
    text: SlackText


@final
class SlackPayload(TypedDict):
    """The webhook's JSON body."""

    text: str
    blocks: NotRequired[list[SlackBlock]]
    unfurl_links: bool
    unfurl_media: bool


@final
class SlackWebhookSender:
    """Sends alerts to a Slack incoming webhook, without link previews.

    The message is made of Block Kit blocks in plain text: the subject as a
    header, then the intro and the details. Slack reads nothing in them as
    formatting, so a "*" or "_" in a site's name shows as it is, as on
    Discord and Telegram. The plain "text" alongside is what notifications
    show.
    """

    # Slack cuts or refuses longer messages.
    MAX_LENGTH: Final = 40000
    # The longest text of a header block.
    HEADER_LENGTH: Final = 150
    # The longest text of a section block.
    SECTION_LENGTH: Final = 3000

    __slots__ = ("_poster", "_url")

    def __init__(self, poster: WebhookPoster, url: str) -> None:
        """``url``: the webhook URL, https://hooks.slack.com/services/...; a secret.

        Raise InvalidAlertSetting when it is not an https URL; the message
        leaves the URL out.
        """
        WebhookUrl.assert_https("The Slack webhook URL", "slack_webhook_url", url)
        self._poster = poster
        self._url = Secret(url)

    def __repr__(self) -> str:
        return f"SlackWebhookSender(url={self._url!r})"

    def send(self, alert: Alert) -> None:
        self._poster.post("Slack", self._url.reveal(), self.payload(alert))

    @staticmethod
    def payload(alert: Alert) -> SlackPayload:
        """The webhook's JSON body.

        "blocks" is left out when the alert has no text for one (an empty
        custom message).
        """
        blocks: list[SlackBlock] = []
        body = "\n".join([alert.intro, *alert.detail_lines()])

        # Slack refuses a block with no text.
        if alert.subject != "":
            blocks.append(
                _block("header", Truncate.to(alert.subject, SlackWebhookSender.HEADER_LENGTH))
            )

        if _php.trim(body) != "":
            blocks.append(_block("section", Truncate.to(body, SlackWebhookSender.SECTION_LENGTH)))

        text = _HALF_ENTITY.sub(
            "…", Truncate.to(_escape(alert.text()), SlackWebhookSender.MAX_LENGTH)
        )

        # Slack may refuse an empty list of blocks; without one it shows the text.
        if not blocks:
            return {"text": text, "unfurl_links": False, "unfurl_media": False}

        return {"text": text, "blocks": blocks, "unfurl_links": False, "unfurl_media": False}


def _block(kind: str, text: str) -> SlackBlock:
    return {"type": kind, "text": {"type": "plain_text", "text": text, "emoji": False}}


def _escape(text: str) -> str:
    """Slack reads <, > and & as markup in the plain "text"."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
