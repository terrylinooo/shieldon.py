"""Google reCAPTCHA v2, the "I'm not a robot" checkbox."""

from collections.abc import Mapping
from typing import Final, final

from shieldon.captcha._encoding import rawurlencode
from shieldon.captcha.form_options import FormOptions
from shieldon.captcha.html import Html
from shieldon.captcha.site_verification import SiteVerification
from shieldon.contracts.form_poster import FormPoster
from shieldon.inspection.visitor import Visitor


@final
class ReCaptcha:
    """Google reCAPTCHA v2, the "I'm not a robot" checkbox.

    The page loads Google's script, so a Content-Security-Policy must allow
    https://www.google.com/recaptcha/ and https://www.gstatic.com/recaptcha/.
    """

    FIELD: Final = "g-recaptcha-response"

    VERIFY_URL: Final = "https://www.google.com/recaptcha/api/siteverify"

    __slots__ = ("_site_key", "_verification")

    def __init__(self, poster: FormPoster, site_key: str, secret_key: str) -> None:
        """Raise ValueError when a key is empty."""
        SiteVerification.assert_site_key(site_key)
        self._site_key = site_key
        self._verification = SiteVerification(poster, self.VERIFY_URL, secret_key, self.FIELD)

    def __repr__(self) -> str:
        return f"ReCaptcha(site_key={self._site_key!r})"

    def form(self, visitor: Visitor, options: FormOptions) -> str:
        """The widget, Google's script in the visitor's language, and a noscript note."""
        return (
            f'<div class="g-recaptcha" data-sitekey="{Html.escape(self._site_key)}"></div>'
            '<script src="https://www.google.com/recaptcha/api.js?hl='
            f'{Html.escape(rawurlencode(options.locale))}" async defer{Html.nonce(options.nonce)}>'
            f"</script>{Html.noscript(options)}"
        )

    def verify(self, visitor: Visitor, input: Mapping[str, object]) -> bool:
        """Whether Google confirms the token."""
        return self._verification.confirm(visitor, input) is not None
