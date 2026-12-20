"""Cloudflare Turnstile."""

from collections.abc import Mapping
from typing import Final, final

from shieldon import _php
from shieldon.captcha.form_options import FormOptions
from shieldon.captcha.html import Html
from shieldon.captcha.site_verification import SiteVerification
from shieldon.contracts.form_poster import FormPoster
from shieldon.inspection.visitor import Visitor


@final
class Turnstile:
    """Cloudflare Turnstile. Works on any site, proxied by Cloudflare or not.

    The page loads Cloudflare's script, so a Content-Security-Policy must
    allow https://challenges.cloudflare.com for scripts and frames.
    """

    FIELD: Final = "cf-turnstile-response"

    VERIFY_URL: Final = "https://challenges.cloudflare.com/turnstile/v0/siteverify"

    __slots__ = ("_site_key", "_verification")

    def __init__(self, poster: FormPoster, site_key: str, secret_key: str) -> None:
        """Raise ValueError when a key is empty."""
        SiteVerification.assert_site_key(site_key)
        self._site_key = site_key
        self._verification = SiteVerification(poster, self.VERIFY_URL, secret_key, self.FIELD)

    def __repr__(self) -> str:
        return f"Turnstile(site_key={self._site_key!r})"

    def form(self, visitor: Visitor, options: FormOptions) -> str:
        """The widget in the visitor's language, Cloudflare's script and a noscript note."""
        return (
            f'<div class="cf-turnstile" data-sitekey="{Html.escape(self._site_key)}"'
            f' data-language="{Html.escape(_php.lower(options.locale))}"></div>'
            '<script src="https://challenges.cloudflare.com/turnstile/v0/api.js" async defer'
            f"{Html.nonce(options.nonce)}></script>{Html.noscript(options)}"
        )

    def verify(self, visitor: Visitor, input: Mapping[str, object]) -> bool:
        """Whether Cloudflare confirms the token."""
        return self._verification.confirm(visitor, input) is not None
