"""A CAPTCHA drawn as a PNG: the visitor types the characters in an image."""

import base64
import hmac
import re
import secrets
from collections.abc import Mapping
from typing import Final, final

from shieldon import _php
from shieldon.captcha._signing import mac
from shieldon.captcha.form_options import FormOptions
from shieldon.captcha.html import Html
from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.clock import Clock
from shieldon.contracts.counter_store import CounterStore
from shieldon.imaging import font, png
from shieldon.imaging.canvas import Canvas
from shieldon.inspection.visitor import Visitor

_TOKEN: Final = re.compile(
    r"([a-f0-9]{32})\.([0-9]{1,12})\.([A-Za-z0-9_-]{43})\.([A-Za-z0-9_-]{43})"
)
_ALPHABET: Final = re.compile(r"[A-Z0-9]+")
# PCRE's \s without /u: ASCII white space only.
_SPACES: Final = re.compile(r"[ \t\n\x0b\f\r]+")

# Each font dot is drawn 2 pixels square: glyphs of 10 x 14, near GD's font 5 (9 x 15).
_DOT: Final = 2
_STEP: Final = font.WIDTH * _DOT + 5

_PAPER: Final = (248, 250, 252)
_INK: Final = (15, 23, 42)
_NOISE: Final = (71, 85, 105)


@final
class ImageCaptcha:
    """A CAPTCHA drawn as a PNG: the visitor types the characters in an image.

    It needs no third-party service and no session.

    The form carries a signed token instead of server-side state: a random
    nonce, an expiry, an HMAC that proves Shieldon issued them to this IP,
    and an HMAC over the same values and the answer. The answer itself is
    never sent. Each token is good for one try: the first answer posted with
    it spends it in the CounterStore, right or wrong, so an image cannot be
    guessed at repeatedly or replayed. Forged tokens are refused before the
    store is written. The store must be shared by every worker, as for the
    filters. A token dated up to CLOCK_SKEW seconds beyond the lifetime
    passes, for servers whose clocks differ a little; the expiry is signed,
    so this cannot lengthen a token.

    Answers are case-insensitive and ignore spaces. The default alphabet
    leaves out look-alikes (0/O, 1/I). An image is no use to visitors who
    cannot see it; offer them the contact link of the challenge page, or a
    provider with an audio fallback (reCAPTCHA v2).

    Every ``form()`` call draws a new image in pure Python, a few
    milliseconds of CPU: every challenged request and every wrong answer
    pays it.
    """

    ANSWER: Final = "shieldon_captcha"

    TOKEN: Final = "shieldon_captcha_token"  # NOSONAR(S6418) # noqa: S105 -- a form field name

    # Seconds a token may be dated beyond the lifetime, for servers whose clocks differ.
    CLOCK_SKEW: Final = 5

    __slots__ = (
        "_alphabet",
        "_clock",
        "_counters",
        "_height",
        "_length",
        "_secret",
        "_ttl",
        "_width",
    )

    def __init__(
        self,
        secret: str,
        counters: CounterStore,
        clock: Clock,
        length: int = 6,
        ttl: int = 600,
        width: int = 200,
        height: int = 64,
        alphabet: str = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789",
    ) -> None:
        """Raise ValueError when an option is out of range.

        ``secret`` is at least 16 bytes, kept on the server. ``ttl`` is the
        seconds a visitor has to answer; ``alphabet`` the upper-case letters
        and digits to draw from.
        """
        secret_bytes = _php.utf8_bytes(secret)

        if len(secret_bytes) < 16:
            msg = "The image CAPTCHA secret must be at least 16 bytes long."
            raise ValueError(msg)

        if length < 4 or length > 12:
            msg = f"The image CAPTCHA length must be between 4 and 12, {length} given."
            raise ValueError(msg)

        if ttl < 1:
            msg = f"The image CAPTCHA lifetime must be at least one second, {ttl} given."
            raise ValueError(msg)

        if width < 80 or width > 600 or height < 30 or height > 200:
            msg = "The image CAPTCHA must be 80 to 600 pixels wide and 30 to 200 high."
            raise ValueError(msg)

        if not _ALPHABET.fullmatch(alphabet):
            msg = "The image CAPTCHA alphabet may only contain upper-case letters and digits."
            raise ValueError(msg)

        self._secret = secret_bytes
        self._counters = counters
        self._clock = clock
        self._length = length
        self._ttl = ttl
        self._width = width
        self._height = height
        self._alphabet = alphabet

    def __repr__(self) -> str:
        return f"ImageCaptcha(length={self._length}, ttl={self._ttl})"

    def form(self, visitor: Visitor, options: FormOptions) -> str:
        """The image, its label, the answer field and the signed token."""
        code = "".join(secrets.choice(self._alphabet) for _ in range(self._length))
        nonce = secrets.token_hex(16)
        expires = str(Timestamp.of(self._clock.now()) + self._ttl)
        token = ".".join(
            (
                nonce,
                expires,
                self._mac("token", nonce, expires, visitor.ip),
                self._mac("answer", nonce, expires, visitor.ip, code),
            )
        )
        image = base64.b64encode(self._draw(code)).decode("ascii")
        alt = Html.escape(
            options.text("image.alt", "Distorted characters to type into the field below")
        )
        label = Html.escape(options.text("image.label", "Type the characters shown in the image"))

        return (
            '<div class="shieldon-image-captcha">'
            f'<img src="data:image/png;base64,{image}" alt="{alt}"'
            f' width="{self._width}" height="{self._height}">'
            f'<label for="shieldon-captcha-answer">{label}</label>'
            f'<input id="shieldon-captcha-answer" name="{self.ANSWER}" type="text" dir="ltr"'
            ' required autofocus autocomplete="off" autocapitalize="characters"'
            f' spellcheck="false" maxlength="{self._length * 2}">'
            f'<input type="hidden" name="{self.TOKEN}" value="{token}">'
            "</div>"
        )

    def verify(self, visitor: Visitor, input: Mapping[str, object]) -> bool:
        """Whether the answer matches the token's, which is spent by this call."""
        answer = input.get(self.ANSWER)
        token = input.get(self.TOKEN)

        if not isinstance(answer, str) or not isinstance(token, str):
            return False

        parts = _TOKEN.fullmatch(token)
        if parts is None:
            return False

        nonce, expires, token_mac, answer_mac = parts.groups()
        left = int(expires) - Timestamp.of(self._clock.now())

        if (
            left <= 0
            or left > self._ttl + self.CLOCK_SKEW
            or not hmac.compare_digest(
                self._mac("token", nonce, expires, visitor.ip).encode(), token_mac.encode()
            )
        ):
            return False

        # Spend the token before comparing, so a wrong answer costs the image too.
        if self._counters.increment(f"shieldon:captcha:{nonce}", left) != 1:
            return False

        typed = _php.upper(_SPACES.sub("", answer))

        return len(_php.utf8_bytes(typed)) == self._length and hmac.compare_digest(
            self._mac("answer", nonce, expires, visitor.ip, typed).encode(), answer_mac.encode()
        )

    def _mac(self, purpose: str, *values: str) -> str:
        return mac(self._secret, "shieldon-image-captcha-v1", purpose, *values)

    def _draw(self, code: str) -> bytes:
        """The code on a small canvas, scaled up so the glyphs blur and stretch, then noise."""
        text = Canvas(self._length * _STEP + 8, font.HEIGHT * _DOT + 10)
        text.fill(0, 0, text.width - 1, text.height - 1, _PAPER)

        for i, char in enumerate(code):
            x = 4 + i * _STEP + _php.random_int(-1, 2)
            font.draw(text, x, _php.random_int(1, 9), char, _INK, _DOT)

        image = text.resampled((0, 0, text.width, text.height), self._width, self._height)

        for _ in range(5):
            image.line(
                0,
                _php.random_int(0, self._height - 1),
                self._width - 1,
                _php.random_int(0, self._height - 1),
                _NOISE,
                2,
            )

        for _ in range(self._width * self._height // 40):
            image.set(
                _php.random_int(0, self._width - 1),
                _php.random_int(0, self._height - 1),
                _NOISE,
            )

        return png.encode(image)
