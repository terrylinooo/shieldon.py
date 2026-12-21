"""The pages the middleware answers a blocked or challenged visitor with."""

import re
from typing import Final, Protocol, final

from shieldon import _php
from shieldon.captcha.form_options import FormOptions
from shieldon.captcha.html import Html
from shieldon.enums.action import Action
from shieldon.inspection.verdict import Verdict

_STYLE_END: Final = re.compile("</style", re.IGNORECASE)


class Pages(Protocol):
    """The pages the middleware answers a blocked or challenged visitor with.

    Implement it to show them in your site's style and language. Every
    method returns a whole HTML document.
    """

    def blocked(self, verdict: Verdict) -> str:
        """The page for a visitor who is denied (403) or queued (503)."""

    def challenge(self, form: str, styles: str | None, options: FormOptions) -> str:
        """The page around the challenge ``form``, a complete ``<form>`` element.

        ``styles`` is the CAPTCHA's stylesheet when it has one (plain CSS,
        for a ``<style>`` in the ``<head>``, with ``options.nonce``).
        ``options.retry`` says the visitor's last answer failed.
        """


@final
class DefaultPages:
    """Plain English pages with no outside resources.

    ``show_reason`` adds the verdict's reason code ("minutely_limit", ...)
    to the blocked page, as Laravel's ``shieldon.pages.show_reason``; off
    by default, so a client learns nothing of which rule caught it.
    """

    __slots__ = ("_show_reason",)

    def __init__(self, *, show_reason: bool = False) -> None:
        self._show_reason = show_reason

    def blocked(self, verdict: Verdict) -> str:
        visible = verdict.visible_context()

        if verdict.action is Action.QUEUE:
            title = "Please wait"
            text = "The site is busy. Please try again in a moment."
            position = visible.get("position")
            if _php.is_int(position):
                text += f" You are number {position} in the queue."
        else:
            title = "Access denied"
            text = "Your request was blocked by the site's firewall."

        retry_after = visible.get("retry_after")
        if _php.is_int(retry_after):
            text += f" You may try again in {retry_after} seconds."

        body = f"<h1>{title}</h1><p>{Html.escape(text)}</p>"
        if self._show_reason and verdict.reason is not None:
            body += f"<p>Reason: <code>{Html.escape(verdict.reason.value)}</code></p>"

        return _document(title, body, None, None)

    def challenge(self, form: str, styles: str | None, options: FormOptions) -> str:
        notice = (
            "<p>That was not right. Please try again.</p>"
            if options.retry
            else "<p>Please confirm you are a person to continue.</p>"
        )

        return _document(
            "Checking your browser", f"<h1>One moment</h1>{notice}{form}", styles, options.nonce
        )


def _document(title: str, body: str, styles: str | None, nonce: str | None) -> str:
    # "</style" escaped, as Laravel's VerdictResponder does, so a driver's CSS
    # cannot end the element.
    style = ""
    if styles is not None:
        style = f"<style{Html.nonce(nonce)}>{_STYLE_END.sub(lambda _: '<\\/style', styles)}</style>"

    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<meta name="robots" content="noindex"><title>{title}</title>{style}</head>'
        f"<body>{body}</body></html>"
    )
