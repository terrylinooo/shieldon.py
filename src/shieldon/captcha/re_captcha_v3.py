"""Google reCAPTCHA v3: no puzzle, Google scores the visitor."""

import re
from collections.abc import Mapping
from typing import Final, final

from shieldon.captcha._encoding import rawurlencode
from shieldon.captcha.form_options import FormOptions
from shieldon.captcha.html import Html
from shieldon.captcha.re_captcha import ReCaptcha
from shieldon.captcha.site_verification import SiteVerification
from shieldon.contracts.form_poster import FormPoster
from shieldon.inspection.visitor import Visitor

_ACTION: Final = re.compile(r"[A-Za-z0-9_/]{1,100}")

# The script that fills the token in when the form is sent; {site_key} and
# {action} are JavaScript literals.
_SCRIPT: Final = """(function () {
    var field = document.getElementById('shieldon-recaptcha-token');
    var form = field.form;
    if (!form) { return; }
    form.addEventListener('submit', function (event) {
        // Without Google's script (blocked by a CSP or the network)
        // the form is sent as it is, and the empty token fails
        // visibly instead of leaving the button dead.
        if (field.value !== '' || typeof grecaptcha === 'undefined') { return; }
        event.preventDefault();
        grecaptcha.ready(function () {
            grecaptcha.execute(%(site_key)s, { action: %(action)s }).then(function (token) {
                field.value = token;
                form.submit();
            });
        });
    });
})();"""


def _number(value: float) -> str:
    """A number as PHP's sprintf("%s") writes a float: "1.5", "2", "1.0E-5", "INF", "NAN".

    PHP prints 14 significant digits (its ``precision`` setting), as C's
    ``%.14G`` does, with at least one decimal in an exponent's mantissa.
    """
    mantissa, exponential, exponent = f"{value:.14G}".partition("E")
    if not exponential:
        return mantissa
    if "." not in mantissa:
        mantissa += ".0"
    return f"{mantissa}E{exponent[0]}{exponent[1:].lstrip('0')}"


@final
class ReCaptchaV3:
    """Google reCAPTCHA v3: no puzzle, Google scores the visitor from 0.0 (a bot) to 1.0 (a person).

    A token passes when Google confirms it, it was made for ``action`` and
    its score is at least ``min_score``. A visitor scored below the
    threshold has no puzzle to fall back on and stays challenged; prefer
    reCAPTCHA v2 or Turnstile when that matters. The Content-Security-Policy
    needs the same sources as reCAPTCHA v2, and the page's nonce for the
    inline script.
    """

    __slots__ = ("_action", "_min_score", "_site_key", "_verification")

    def __init__(
        self,
        poster: FormPoster,
        site_key: str,
        secret_key: str,
        min_score: float = 0.5,
        action: str = "shieldon_challenge",
    ) -> None:
        """Raise ValueError when a key is empty, the score is outside 0 to 1 or the action is bad.

        The action may only hold letters, digits, "_" and "/".
        """
        SiteVerification.assert_site_key(site_key)

        if not 0.0 <= min_score <= 1.0:
            msg = f"The reCAPTCHA v3 score must be between 0 and 1, {_number(min_score)} given."
            raise ValueError(msg)

        if not _ACTION.fullmatch(action):
            msg = 'The reCAPTCHA v3 action may only contain letters, digits, "_" and "/".'
            raise ValueError(msg)

        self._site_key = site_key
        self._min_score = min_score
        self._action = action
        self._verification = SiteVerification(
            poster, ReCaptcha.VERIFY_URL, secret_key, ReCaptcha.FIELD
        )

    def __repr__(self) -> str:
        return f"ReCaptchaV3(site_key={self._site_key!r}, action={self._action!r})"

    def form(self, visitor: Visitor, options: FormOptions) -> str:
        """A hidden field and a script that fills it with a fresh token when the form is sent.

        Tokens expire after two minutes, so it is not fetched when the page
        loads. When Google's script did not load, the form is posted without
        a token and fails like a wrong answer.
        """
        nonce = Html.nonce(options.nonce)
        script = _SCRIPT % {"site_key": Html.js(self._site_key), "action": Html.js(self._action)}

        return (
            f'<input type="hidden" id="shieldon-recaptcha-token" name="{ReCaptcha.FIELD}" value="">'
            '<script src="https://www.google.com/recaptcha/api.js?render='
            f"{Html.escape(rawurlencode(self._site_key))}"
            f'&amp;hl={Html.escape(rawurlencode(options.locale))}"{nonce}></script>'
            f"<script{nonce}>{script}</script>{Html.noscript(options)}"
        )

    def verify(self, visitor: Visitor, input: Mapping[str, object]) -> bool:
        """Whether Google confirms the token, for the action, with a high enough score."""
        answer = self._verification.confirm(visitor, input)
        if answer is None:
            return False

        score = answer.get("score")

        return (
            answer.get("action") == self._action
            and isinstance(score, int | float)
            and not isinstance(score, bool)
            and score >= self._min_score
        )
