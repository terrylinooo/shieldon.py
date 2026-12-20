"""The server-side check reCAPTCHA and Turnstile share (internal)."""

from collections.abc import Mapping
from typing import Final, final

from shieldon import _php
from shieldon.contracts.form_poster import FormPoster
from shieldon.inspection.visitor import Visitor


@final
class SiteVerification:
    """The server-side check that reCAPTCHA and Turnstile share.

    Post the token from the form, with the secret key and the visitor's IP,
    to the provider's siteverify endpoint.
    """

    # Tokens are a few hundred to about two thousand characters; anything
    # longer is not sent to the provider.
    MAX_TOKEN_LENGTH: Final = 4096

    __slots__ = ("_field", "_poster", "_secret", "_url")

    def __init__(self, poster: FormPoster, url: str, secret: str, field: str) -> None:
        """Raise ValueError when the secret key is empty."""
        if _php.trim(secret) == "":
            msg = "The CAPTCHA secret key must not be empty."
            raise ValueError(msg)
        self._poster = poster
        self._url = url
        self._secret = secret
        self._field = field

    def __repr__(self) -> str:
        return f"SiteVerification(url={self._url!r}, field={self._field!r})"

    def confirm(self, visitor: Visitor, input: Mapping[str, object]) -> dict[str, object] | None:
        """The provider's answer when it confirms the token, otherwise None."""
        token = input.get(self._field)

        if (
            not isinstance(token, str)
            or token == ""
            or len(_php.utf8_bytes(token)) > self.MAX_TOKEN_LENGTH
        ):
            return None

        answer = self._poster.post(
            self._url,
            {"secret": self._secret, "response": token, "remoteip": visitor.ip},
        )

        return answer if answer is not None and answer.get("success") is True else None

    @staticmethod
    def assert_site_key(site_key: str) -> None:
        """Raise ValueError when the site key is empty."""
        if _php.trim(site_key) == "":
            msg = "The CAPTCHA site key must not be empty."
            raise ValueError(msg)
