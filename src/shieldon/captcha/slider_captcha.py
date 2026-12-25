"""A slider puzzle: the visitor drags a jigsaw piece into the gap cut out of a picture."""

import base64
import contextlib
import hashlib
import hmac
import itertools
import math
import os
import re
import secrets
import threading
from collections.abc import Mapping, Sequence
from importlib import resources
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import ClassVar, Final, final

from shieldon import _php
from shieldon.captcha._signing import mac
from shieldon.captcha.form_options import FormOptions
from shieldon.captcha.has_styles import HasStyles
from shieldon.captcha.html import Html
from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.clock import Clock
from shieldon.contracts.counter_store import CounterStore
from shieldon.imaging import png
from shieldon.imaging.canvas import Canvas, blend_table
from shieldon.imaging.quantize import quantize
from shieldon.inspection.visitor import Visitor
from shieldon.net.ip_address import IpAddress

# The package's files, read through importlib so a zipped install reads them too.
_HERE: Final = resources.files("shieldon.captcha")

_TOKEN: Final = re.compile(
    r"([a-f0-9]{32})\.([0-9]{1,12})\.([A-Za-z0-9_-]{43})\.([A-Za-z0-9_-]{43})"
)

# "t,x,y" points (milliseconds since the start, the piece's x, the pointer's
# vertical drift), ";" between them.
_TRAIL: Final = re.compile(
    r"[0-9]{1,7},[0-9]{1,4},-?[0-9]{1,4}(?:;[0-9]{1,7},[0-9]{1,4},-?[0-9]{1,4}){0,299}"
)
_X: Final = re.compile(r"0|[1-9][0-9]{0,3}")
_DURATION: Final = re.compile(r"0|[1-9][0-9]{0,6}")

# The longest trail the pattern can match: 300 points of at most 7 + 4 + 5
# digits and signs, and separators.
_MAX_TRAIL_LENGTH: Final = 300 * 19

# Blank pixels around the piece, wide enough for its outline, which would be
# cut off at the picture's left edge otherwise.
_PADDING: Final = 4

# A refresh arrow, drawn here rather than taken from a font, where the glyph varies.
_REFRESH_ICON: Final = (
    '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" focusable="false">'
    '<path d="M20 12a8 8 0 1 1-2.34-5.66M20 4v5h-5" fill="none" stroke="currentColor"'
    ' stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>'
)

_BLOCKED: Final = (
    "This check runs a script in your browser. If this message stays, JavaScript is off or"
    " blocked: turn it on and reload the page, or, if it is on, the site's security settings"
    " are blocking the check; please contact the site."
)

type _Outside = list[tuple[int, int, float]]
type _Inside = list[tuple[int, int, float, float]]
type _Rgb = tuple[int, int, int]


def _round(value: float) -> int:
    """PHP's round(): halves away from zero."""
    return math.floor(value + 0.5) if value >= 0 else -math.floor(-value + 0.5)


def _check_limits(
    ttl: int, min_duration: int, max_misses: int, miss_window: int, ipv6_prefix: int
) -> None:
    """Raise ValueError unless the lifetime, the drag time and the miss limit are in range."""
    if ttl < 1:
        msg = f"The slider CAPTCHA lifetime must be at least one second, {ttl} given."
        raise ValueError(msg)

    if min_duration < 0 or min_duration > 5000 or min_duration >= ttl * 1000:
        msg = (
            "The slider CAPTCHA minimum duration must be between 0 and 5000 milliseconds"
            f" and shorter than the lifetime, {min_duration} given."
        )
        raise ValueError(msg)

    if max_misses < 0 or max_misses > 100:
        msg = f"The slider CAPTCHA miss limit must be between 0 (off) and 100, {max_misses} given."
        raise ValueError(msg)

    if miss_window < 60 or miss_window > 86400:
        msg = (
            "The slider CAPTCHA miss window must be between 60 and 86400 seconds,"
            f" {miss_window} given."
        )
        raise ValueError(msg)

    if ipv6_prefix < 1 or ipv6_prefix > 128:
        msg = f"The slider CAPTCHA IPv6 prefix must be between 1 and 128 bits, {ipv6_prefix} given."
        raise ValueError(msg)


def _hex_mac(secret: bytes, value: str) -> str:
    return hmac.new(secret, _php.utf8_bytes(value), hashlib.sha256).hexdigest()


@final
class SliderCaptcha(HasStyles):
    """A slider puzzle: the visitor drags a jigsaw piece into the gap cut out of a picture.

    Or moves it with the arrow keys. No third party, no session, no typing.
    Its upside is usability on touch screens, nothing more.

    What it does not stop. A script that never looks at the picture and
    posts any x within reach passes (2 x tolerance + 1) / positions of its
    tries, about 5% at the defaults; the constructor refuses settings above
    MAX_BLIND_RATE, and the miss limit below caps the tries. A script that
    looks finds the gap: the shading of the gap changes with every render,
    which defeats a fixed-multiple comparison, but template matching, edge
    detection or a vision model still find it. A decoy gap may be cut to its
    right, always fainter: it is there for people. The drag checks are made
    by the visitor's browser, so a bot can send any duration and trail it
    likes; they raise the cost of a script, nothing more.

    The miss limit: answers are counted per client (an IPv4 address or an
    IPv6 network of ``ipv6_prefix`` bits, as the filters count) in the
    CounterStore. Each answer with an authentic token reserves one try with
    an atomic increment before it is checked, so answers posted at once
    count as they arrive, not after their verdicts; a pass clears the count,
    a miss keeps its try. Once a client has used ``max_misses`` tries within
    ``miss_window`` seconds of its first, ``verify()`` refuses without
    looking and ``form()`` says how long to wait. A forged token is refused
    before the count, so nobody can lock out another address. A
    ``max_misses`` of 0 turns the limit off. The limit locks out everyone
    challenged behind the same address (a carrier's NAT, an office /64).

    The answer stays on the server's side without server-side state. The
    token is nonce.expires.tokenmac.answermac: the answer HMAC covers the
    nonce, expiry, visitor's IP and the gap's x, and the token HMAC covers
    all of those but x, the answer HMAC included, so a forged or altered
    token is refused before the store is written, as is a malformed answer.
    The first answer posted with a token spends it, right or wrong; then the
    answer HMAC is recomputed for each x within the tolerance of the posted
    one, so x cannot be found offline without the secret.

    The behaviour checks, lenient so as not to turn people away: the drag
    lasted at least ``min_duration`` milliseconds and no longer than the
    token; a pointer drag has a trail of at least MIN_TRAIL_POINTS points
    with times that never go back, ends where the answer says, and is not a
    perfectly straight line at a perfectly even speed. Keyboard users leave
    no trail: their answer says "keyboard" and only the duration is checked.

    Every ``form()`` call draws two PNGs in pure Python, inlined as data:
    URIs: the picture (256 colours) and the piece (with alpha). Backgrounds
    must be PNG files. The browser script (``scripts/slider.js``) is inlined
    with the page's CSP nonce; the styles come from ``styles()``
    (``HasStyles``), for the page's ``<head>``.
    """

    ANSWER: Final = "shieldon_slider"

    TOKEN: Final = "shieldon_slider_token"  # NOSONAR(S6418) # noqa: S105 -- a form field name

    DURATION: Final = "shieldon_slider_duration"

    TRAIL: Final = "shieldon_slider_trail"

    # The trail of an answer given with the keyboard.
    KEYBOARD: Final = "keyboard"

    # Seconds a token may be dated beyond the lifetime, for servers whose clocks differ.
    CLOCK_SKEW: Final = 5

    # The fewest points a pointer trail may have. The script records one every 16 ms or so.
    MIN_TRAIL_POINTS: Final = 5

    # The most points a trail may have; the script keeps fewer.
    MAX_TRAIL_POINTS: Final = 300

    # The largest share of blind guesses the settings may let through:
    # (2 x tolerance + 1) / positions. The defaults give 5.3%.
    MAX_BLIND_RATE: Final = 0.06

    # The largest background picture taken, in pixels.
    MAX_BACKGROUND_PIXELS: Final = 12_000_000

    SCRIPT: ClassVar[Traversable] = _HERE / "scripts" / "slider.js"

    STYLESHEET: ClassVar[Traversable] = _HERE / "styles" / "slider.css"

    # Shapes by piece size and turn, kept for the process. Scaled backgrounds
    # by file and puzzle size, each with the stamp of the version it holds:
    # a new version of a file replaces the old one, so the cache holds one
    # picture per background and size however often the files change.
    _shapes: ClassVar[dict[tuple[int, bool], tuple[_Outside, _Inside]]] = {}
    _pictures: ClassVar[dict[tuple[str, int, int], tuple[str, Canvas]]] = {}
    _lock: ClassVar = threading.Lock()

    __slots__ = (
        "_backgrounds",
        "_cache_directory",
        "_clock",
        "_counters",
        "_height",
        "_ipv6_prefix",
        "_max_misses",
        "_min_duration",
        "_miss_window",
        "_piece_size",
        "_secret",
        "_span",
        "_tab",
        "_tolerance",
        "_ttl",
        "_width",
    )

    def __init__(
        self,
        secret: str,
        counters: CounterStore,
        clock: Clock,
        width: int = 320,
        height: int = 160,
        piece_size: int = 50,
        tolerance: int = 4,
        ttl: int = 300,
        min_duration: int = 300,
        backgrounds: Sequence[str | os.PathLike[str]] = (),
        max_misses: int = 3,
        miss_window: int = 600,
        ipv6_prefix: int = 64,
        cache_directory: str | os.PathLike[str] | None = None,
    ) -> None:
        """Raise ValueError when an option is out of range or a picture cannot be used.

        - ``secret``: at least 16 bytes, kept on the server.
        - ``width`` / ``height``: the picture, 200 to 640 by 100 to 400 pixels.
        - ``piece_size``: the side of the piece's square body, 30 to 80 pixels.
        - ``tolerance``: how many pixels the piece may be off, 1 to 10, within MAX_BLIND_RATE.
        - ``ttl``: seconds a visitor has to solve it.
        - ``min_duration``: the shortest drag accepted, in milliseconds, 0 to 5000.
        - ``backgrounds``: PNG files of at most MAX_BACKGROUND_PIXELS to cut
          the puzzle from, cropped to fit; none draws one.
        - ``max_misses``: wrong answers a client may give within ``miss_window``,
          1 to 100; 0 turns the limit off.
        - ``miss_window``: seconds from a client's first try until its count
          starts over, 60 to 86400.
        - ``ipv6_prefix``: the bits of an IPv6 address that make one client, 1 to 128.
        - ``cache_directory``: a directory the site's user can write, made when
          missing, to keep each background's scaled copy in across
          processes; None keeps it for the process only.
        """
        secret_bytes = _php.utf8_bytes(secret)

        if len(secret_bytes) < 16:
            msg = "The slider CAPTCHA secret must be at least 16 bytes long."
            raise ValueError(msg)

        self._width = width
        self._height = height
        self._piece_size = piece_size
        self._tab = piece_size // 5
        self._span = piece_size + self._tab + 2 * _PADDING
        self._check_size(tolerance)
        _check_limits(ttl, min_duration, max_misses, miss_window, ipv6_prefix)

        directory = None if cache_directory is None else os.fspath(cache_directory)
        if directory == "":
            msg = "The slider CAPTCHA cache directory must be a path, or null for none."
            raise ValueError(msg)

        if isinstance(backgrounds, str):
            msg = "The slider CAPTCHA backgrounds must be a list of files, not one string."
            raise TypeError(msg)

        files = tuple(os.fspath(file) for file in backgrounds)
        for file in files:
            self._assert_picture(file)

        self._secret = secret_bytes
        self._counters = counters
        self._clock = clock
        self._tolerance = tolerance
        self._ttl = ttl
        self._min_duration = min_duration
        self._backgrounds = files
        self._max_misses = max_misses
        self._miss_window = miss_window
        self._ipv6_prefix = ipv6_prefix
        self._cache_directory = directory

    def __repr__(self) -> str:
        return (
            f"SliderCaptcha(width={self._width}, height={self._height},"
            f" piece_size={self._piece_size})"
        )

    def _check_size(self, tolerance: int) -> None:
        """Raise ValueError unless the picture, the piece and the tolerance fit together."""
        width, height, piece_size = self._width, self._height, self._piece_size

        if width < 200 or width > 640 or height < 100 or height > 400:
            msg = (
                "The slider CAPTCHA must be 200 to 640 pixels wide and 100 to 400 high,"
                f" {width}x{height} given."
            )
            raise ValueError(msg)

        if piece_size < 30 or piece_size > 80:
            msg = (
                "The slider CAPTCHA piece size must be between 30 and 80 pixels,"
                f" {piece_size} given."
            )
            raise ValueError(msg)

        # Room for the piece at the start, a gap clear of it and of the right
        # edge, and a gap that fits the height.
        if width < 3 * self._span + 20 or height < self._span + 8:
            msg = (
                f"The slider CAPTCHA piece of {piece_size} pixels needs a picture at least"
                f" {3 * self._span + 20}x{self._span + 8}."
            )
            raise ValueError(msg)

        if tolerance < 1 or tolerance > 10:
            msg = (
                f"The slider CAPTCHA tolerance must be between 1 and 10 pixels, {tolerance} given."
            )
            raise ValueError(msg)

        positions = self._last_x() - self._first_x() + 1
        blind = (2 * tolerance + 1) / positions

        if blind > self.MAX_BLIND_RATE:
            msg = (
                f"The slider CAPTCHA would let a blind guess pass {blind * 100:.1f}% of the time"
                f" (a tolerance of {tolerance} pixels over {positions} positions); at most"
                f" {int(self.MAX_BLIND_RATE * 100)}% is allowed: lower the tolerance, or widen"
                " the picture or shrink the piece."
            )
            raise ValueError(msg)

    def styles(self) -> str:
        """The slider's styles, for a ``<style>`` element in the page's ``<head>``.

        Shieldon's challenge layout includes them; a page of your own must
        too, or the puzzle is not laid out. Raise RuntimeError when the
        stylesheet is missing or could end its ``<style>`` element early.
        """
        try:
            css = self.STYLESHEET.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as error:
            msg = "The slider CAPTCHA stylesheet is missing or ends its <style> element early."
            raise RuntimeError(msg) from error

        if "</style" in _php.lower(css):
            msg = "The slider CAPTCHA stylesheet is missing or ends its <style> element early."
            raise RuntimeError(msg)

        return css

    def form(self, visitor: Visitor, options: FormOptions) -> str:
        """The picture with its gap, the piece, the track, a refresh button, fields and script.

        The piece is a column as high as the picture, transparent but for
        the piece at the gap's height, so only x moves. The track and refresh
        button stay hidden until the script runs; until then the status line
        says what to do when it does not. A client over the miss limit gets
        only the status line, saying how long to wait at most: the window
        counts from its first try, so ``:minutes`` is the whole window,
        rounded up. The picture and the track are left to right on a
        right-to-left page too.
        """

        def text(key: str, default: str) -> str:
            return Html.escape(options.text(f"slider.{key}", default))

        if self._max_misses > 0 and self._counters.get(self._miss_key(visitor)) >= self._max_misses:
            minutes = str(math.ceil(self._miss_window / 60))
            locked = text(
                "locked",
                "Too many wrong tries. Please wait up to :minutes min, then reload the page.",
            )
            return (
                '<div class="shieldon-slider-captcha" data-locked="true">'
                '<p class="shieldon-slider-status" role="status" aria-live="polite">'
                f"{locked.replace(':minutes', minutes)}</p></div>"
            )

        x = _php.random_int(self._first_x(), self._last_x())
        y = _php.random_int(4, self._height - self._span - 4)
        picture, kind, piece = self._draw(x, y, self._decoy(x))

        nonce = secrets.token_hex(16)
        expires = str(Timestamp.of(self._clock.now()) + self._ttl)
        answer_mac = self._mac("answer", nonce, expires, visitor.ip, str(x))
        token = ".".join(
            (nonce, expires, self._mac("token", nonce, expires, visitor.ip, answer_mac), answer_mac)
        )
        top = self._width - self._span
        refresh = text("refresh", "Get a new puzzle")

        return (
            f'<div class="shieldon-slider-captcha" data-max="{top}"'
            f' data-submit="{"manual" if options.retry else "auto"}"'
            ' data-hint="'
            + text(
                "hint",
                "Drag the slider, or move it with the arrow keys and press Enter, to fit the"
                " piece into the gap.",
            )
            + f'" data-done="{text("done", "Sending your answer…")}"'
            f' data-ready="{text("ready", "Press the button to send your answer.")}">'
            '<div class="shieldon-slider-panel" dir="ltr">'
            f'<img class="shieldon-slider-picture" src="data:{kind};base64,'
            f'{base64.b64encode(picture).decode("ascii")}"'
            f' alt="{text("alt", "A picture with a piece cut out")}"'
            f' width="{self._width}" height="{self._height}">'
            '<img class="shieldon-slider-piece" src="data:image/png;base64,'
            f'{base64.b64encode(piece).decode("ascii")}" alt=""'
            f' width="{self._span}" height="{self._height}">'
            f'<button type="button" class="shieldon-slider-refresh" aria-label="{refresh}"'
            f' title="{refresh}" hidden>{_REFRESH_ICON}</button>'
            "</div>"
            '<div class="shieldon-slider-track" dir="ltr" hidden>'
            '<span class="shieldon-slider-label" dir="auto" aria-hidden="true">'
            f"{text('track', 'Drag to fit the piece')}</span>"
            '<div class="shieldon-slider-rail"><div class="shieldon-slider-fill"></div>'
            '<div class="shieldon-slider-handle" role="slider" tabindex="0"'
            f' aria-label="{text("handle", "Position of the piece")}" aria-valuemin="0"'
            f' aria-valuemax="{top}" aria-valuenow="0"></div>'
            "</div></div>"
            '<p class="shieldon-slider-status" role="status" aria-live="polite">'
            f"{text('blocked', _BLOCKED)}</p>"
            f'<input type="hidden" name="{self.ANSWER}" value="">'
            f'<input type="hidden" name="{self.DURATION}" value="">'
            f'<input type="hidden" name="{self.TRAIL}" value="">'
            f'<input type="hidden" name="{self.TOKEN}" value="{token}">'
            f"</div>{Html.script(self.SCRIPT, options.nonce)}"
        )

    def verify(self, visitor: Visitor, input: Mapping[str, object]) -> bool:
        """Whether the piece fits the gap and the drag looks like a person's; spends the token."""
        x = input.get(self.ANSWER)
        token = input.get(self.TOKEN)
        duration = input.get(self.DURATION)
        trail = input.get(self.TRAIL)

        if (
            not isinstance(x, str)
            or not isinstance(token, str)
            or not isinstance(duration, str)
            or not isinstance(trail, str)
            or len(_php.utf8_bytes(trail)) > _MAX_TRAIL_LENGTH
            or _X.fullmatch(x) is None
            or int(x) > self._width - self._span
            or _DURATION.fullmatch(duration) is None
            or (trail != self.KEYBOARD and _TRAIL.fullmatch(trail) is None)
        ):
            return False

        spent = self._spend(visitor, token)
        if spent is None:
            return False

        nonce, expires, answer_mac = spent
        misses = self._miss_key(visitor)

        # Then reserve a try, with one atomic increment, before the answer is
        # looked at, so answers posted at once each take a try as they arrive.
        if (
            self._max_misses > 0
            and self._counters.increment(misses, self._miss_window) > self._max_misses
        ):
            return False

        match = False
        for candidate in range(int(x) - self._tolerance, int(x) + self._tolerance + 1):
            # Every candidate is compared, so the time does not tell which matched.
            match = (
                hmac.compare_digest(
                    self._mac("answer", nonce, expires, visitor.ip, str(candidate)).encode(),
                    answer_mac.encode(),
                )
                or match
            )

        if match and self._moved(int(x), int(duration), trail):
            if self._max_misses > 0:
                self._counters.forget(misses)
            return True

        # A miss keeps the try it reserved.
        return False

    def _spend(self, visitor: Visitor, token: str) -> tuple[str, str, str] | None:
        """Nonce, expiry and answer MAC of an authentic token, spent by this call; else None."""
        parts = _TOKEN.fullmatch(token)
        if parts is None:
            return None

        nonce, expires, token_mac, answer_mac = parts.groups()
        left = int(expires) - Timestamp.of(self._clock.now())

        if (
            left <= 0
            or left > self._ttl + self.CLOCK_SKEW
            or not hmac.compare_digest(
                self._mac("token", nonce, expires, visitor.ip, answer_mac).encode(),
                token_mac.encode(),
            )
        ):
            return None

        # Spend the token before looking at the answer, so a wrong answer or
        # a failed drag check costs the puzzle too. A token sent again (a
        # reload that re-posts the form) stops here, before the miss count:
        # it is not a new try.
        if self._counters.increment(f"shieldon:captcha:slider:{nonce}", left) != 1:
            return None

        return nonce, expires, answer_mac

    def _first_x(self) -> int:
        return self._span + 10

    def _last_x(self) -> int:
        return self._width - self._span - 4

    def _miss_key(self, visitor: Visitor) -> str:
        return "shieldon:captcha:slider:misses:" + IpAddress.client_key(
            visitor.ip, self._ipv6_prefix
        )

    def _moved(self, x: int, duration: int, trail: str) -> bool:
        """The drag checks: how long it took, and for a pointer, its trail."""
        if duration < self._min_duration or duration > self._ttl * 1000:
            return False

        if trail == self.KEYBOARD:
            return True

        points = [tuple(int(value) for value in point.split(",")) for point in trail.split(";")]

        if len(points) < self.MIN_TRAIL_POINTS:
            return False

        first, last = points[0], points[-1]

        if last[0] <= first[0] or last[0] > duration or abs(last[1] - x) > self._tolerance:
            return False

        drift = {first[2]}
        speeds: list[float] = []

        for before, (time, position, offset) in itertools.pairwise(points):
            if time < before[0]:
                return False
            if time > before[0]:
                speeds.append((position - before[1]) / (time - before[0]))
            drift.add(offset)

        # A hand drifts up or down, or changes speed; a scripted line at an
        # even speed does neither.
        return len(drift) > 1 or (bool(speeds) and max(speeds) - min(speeds) >= 0.01)

    def _mac(self, purpose: str, *values: str) -> str:
        return mac(self._secret, "shieldon-slider-captcha-v1", purpose, *values)

    @classmethod
    def _assert_picture(cls, file: str) -> None:
        """Checks the file's header only, so a picture too large to decode is refused here."""
        info = None
        if os.path.isfile(file) and os.access(file, os.R_OK):
            with contextlib.suppress(OSError), open(file, "rb") as handle:
                info = png.header(handle.read(33))

        if info is None:
            msg = f'The slider CAPTCHA background "{file}" must be a readable PNG file.'
            raise ValueError(msg)

        if info.width * info.height > cls.MAX_BACKGROUND_PIXELS:
            msg = (
                f'The slider CAPTCHA background "{file}" is {info.width}x{info.height} pixels;'
                f" at most {cls.MAX_BACKGROUND_PIXELS // 1_000_000} megapixels are taken, since"
                " decoding a larger picture may not fit in memory. Scale it down, to about"
                " twice the puzzle's size."
            )
            raise ValueError(msg)

    def _decoy(self, x: int) -> tuple[int, int] | None:
        """Where a decoy gap goes: right of the real one and clear of it, or None without room.

        Never on the left: a visitor drags from the left and would meet it
        first.
        """
        start = x + self._span + 4

        if start > self._last_x():
            return None

        return (
            _php.random_int(start, self._last_x()),
            _php.random_int(4, self._height - self._span - 4),
        )

    def _draw(self, x: int, y: int, decoy: tuple[int, int] | None) -> tuple[bytes, str, bytes]:
        """The picture with the gap at (x, y) and the decoy, its MIME type, and the piece.

        The gap's look changes with every render (how dark, tinted towards
        which colour, how noisy, how bright and wide its rim), and so does
        the piece's outline. The decoy is fainter and of another shape.
        """
        picture = self._picture()
        piece = Canvas(self._span, self._height, 4)

        edge_light = self._between(0.45, 0.8)
        edge_width = self._between(1.2, 2.6)
        outline = (
            _php.random_int(0, 40),
            _php.random_int(0, 40),
            _php.random_int(20, 60),
        )
        outline_strength = self._between(0.3, 0.6)
        outside, inside = self._shape(turned=False)

        for i, j, distance in outside:
            # An outline outside the piece, so it shows on any picture.
            alpha = self._alpha(outline_strength * (3.0 - distance) / 2.5)
            piece.set(i, y + j, (*outline, alpha))

        for i, j, distance, cover in inside:
            red, green, blue = picture.get(x + i, y + j)
            edge = edge_light if distance > -edge_width else 0.0
            piece.set(
                i,
                y + j,
                (
                    int(red + (255 - red) * edge),
                    int(green + (255 - green) * edge),
                    int(blue + (255 - blue) * edge),
                    self._alpha(cover),
                ),
            )

        darken = self._between(0.3, 0.55)
        rim_light = self._between(0.3, 0.6)
        tint, tint_amount = self._hue(), self._between(0.0, 0.25)
        grain, rim_width = _php.random_int(6, 18), self._between(1.2, 2.6)
        self._cut(picture, x, y, inside, darken, rim_light, (tint, tint_amount, grain, rim_width))

        if decoy is not None:
            # Fainter, and of another shape (the piece turned upside down),
            # so a person sees at once which gap the piece fits.
            self._cut(
                picture,
                decoy[0],
                decoy[1],
                self._shape(turned=True)[1],
                darken * 0.45,
                rim_light * 0.4,
                (tint, tint_amount, grain, rim_width),
            )

        palette, indices = quantize(picture)

        return (
            png.encode_palette(picture.width, picture.height, palette, indices),
            "image/png",
            png.encode(piece),
        )

    def _cut(
        self,
        picture: Canvas,
        x: int,
        y: int,
        pixels: _Inside,
        darken: float,
        rim_light: float,
        look: tuple[_Rgb, float, int, float],
    ) -> None:
        """Cut a gap at (x, y): darkened, tinted and grained inside, lit along the rim."""
        tint, tint_amount, grain, rim_width = look
        keep = (1 - darken) * (1 - tint_amount)
        tinted = (tint[0] * tint_amount, tint[1] * tint_amount, tint[2] * tint_amount)

        for i, j, distance, cover in pixels:
            red, green, blue = picture.get(x + i, y + j)

            if distance > -rim_width:
                light = rim_light * cover
                values = (
                    red + (255 - red) * light,
                    green + (255 - green) * light,
                    blue + (255 - blue) * light,
                )
            else:
                # Subtle pixel grain inside the cut-out.
                noise = _php.random_int(-grain, grain)
                values = (
                    red * keep + tinted[0] + noise,
                    green * keep + tinted[1] + noise,
                    blue * keep + tinted[2] + noise,
                )

            picture.set(x + i, y + j, tuple(max(0, min(255, int(v))) for v in values))

    def _shape(self, *, turned: bool) -> tuple[_Outside, _Inside]:
        """The pixels of the piece's column near its shape, once per piece size and process.

        Those of the outline outside it (i, j, distance) and those inside it
        (i, j, distance, cover), cover being how much of the pixel the shape
        covers. Turned is the decoy's shape, the piece upside down.
        """
        key = (self._piece_size, turned)
        shape = self._shapes.get(key)
        if shape is not None:
            return shape

        outside: _Outside = []
        inside: _Inside = []
        last = self._span - 1

        for j in range(self._span):
            for i in range(self._span):
                distance = self._distance(last - i, last - j) if turned else self._distance(i, j)

                if 0.5 < distance < 3.0:
                    outside.append((i, j, distance))
                elif distance <= 0.5:
                    inside.append((i, j, distance, max(0.0, min(1.0, 0.5 - distance))))

        with self._lock:
            return self._shapes.setdefault(key, (outside, inside))

    def _distance(self, i: int, j: int) -> float:
        """How far (i, j) of the piece's column is outside the piece, in pixels; negative inside.

        The piece is a square with a round tab on its top and right sides and
        a round notch in its left side: the union of a box and two circles,
        less a third circle.
        """
        size = self._piece_size
        tab = self._tab
        # The square's corner, below the top tab and inside the padding.
        px = i + 0.5 - _PADDING
        py = j + 0.5 - (_PADDING + tab)

        dx = max(-px, px - size, 0.0)
        dy = max(-py, py - size, 0.0)
        inner = min(max(-px, px - size, -py, py - size), 0.0)
        box = math.sqrt(dx * dx + dy * dy) + inner

        top_tab = math.hypot(px - size / 2, py) - tab
        right_tab = math.hypot(px - size, py - size / 2) - tab
        notch = math.hypot(px, py - size / 2) - tab * 0.8

        return max(min(box, top_tab, right_tab), -notch)

    def _picture(self) -> Canvas:
        """The picture to cut the puzzle from: a background of the site's, or one drawn."""
        if not self._backgrounds:
            return self._paint()

        file = self._backgrounds[_php.random_int(0, len(self._backgrounds) - 1)]

        return self._crop(self._background(file))

    def _paint(self) -> Canvas:
        """A picture drawn from scratch: a gradient, overlapping translucent shapes and grain."""
        width, height = self._width, self._height
        image = Canvas(width, height)
        start, end = self._hue(), self._hue()

        # Bands of four rows: a smooth enough gradient at a quarter of the calls.
        for row in range(0, height, 4):
            t = row / max(1, height - 1)
            image.fill(
                0,
                row,
                width - 1,
                row + 3,
                tuple(self._mix(start[k], end[k], t) for k in range(3)),
            )

        for _ in range(_php.random_int(14, 20)):
            color = self._hue()
            # GD's alpha, 0 opaque to 127 transparent.
            opacity = 1.0 - _php.random_int(40, 90) / 127
            tables = [blend_table(channel, opacity) for channel in color]
            cx = _php.random_int(0, width)
            cy = _php.random_int(0, height)
            size = _php.random_int(height // 6, height)

            match _php.random_int(0, 2):
                case 0:
                    self._ellipse(image, cx, cy, size, _php.random_int(size // 2, size), tables)
                case 1:
                    for row in range(cy, cy + size // 2 + 1):
                        image.blend_span(row, cx, cx + size, tables)
                case _:
                    corners = [
                        (cx, cy),
                        (cx + _php.random_int(-size, size), cy + _php.random_int(-size, size)),
                        (cx + _php.random_int(-size, size), cy + _php.random_int(-size, size)),
                    ]
                    self._triangle(image, corners, tables)

        for _ in range(width * height // 40):
            # A translucent grey (GD alpha 100).
            grey = _php.random_int(0, 255)
            image.blend(
                _php.random_int(0, width - 1),
                _php.random_int(0, height - 1),
                (grey, grey, grey),
                1.0 - 100 / 127,
            )

        return image

    @staticmethod
    def _ellipse(
        image: Canvas, cx: int, cy: int, width: int, height: int, tables: Sequence[bytes]
    ) -> None:
        a, b = width / 2, height / 2
        reach = int(b)
        for dy in range(-reach, reach + 1):
            half = int(a * math.sqrt(max(0.0, 1.0 - (dy / b) ** 2))) if b else int(a)
            image.blend_span(cy + dy, cx - half, cx + half, tables)

    @staticmethod
    def _triangle(image: Canvas, corners: list[tuple[int, int]], tables: Sequence[bytes]) -> None:
        top = min(cy for _, cy in corners)
        bottom = max(cy for _, cy in corners)
        edges = list(zip(corners, corners[1:] + corners[:1], strict=True))
        for row in range(top, bottom + 1):
            xs: list[float] = []
            for (x0, y0), (x1, y1) in edges:
                if y0 == y1:
                    if row == y0:
                        xs += [x0, x1]
                elif min(y0, y1) <= row <= max(y0, y1):
                    xs.append(x0 + (row - y0) * (x1 - x0) / (y1 - y0))
            image.blend_span(row, _round(min(xs)), _round(max(xs)), tables)

    def _background(self, file: str) -> Canvas:
        """A background file, decoded once and scaled down to cover twice the picture.

        Kept for the rest of the process, the latest version of each file
        only. Decoding is pure Python: a large background takes seconds
        (about 0.6 s a megapixel), once per process. Give ``cache_directory`` to keep the
        scaled copy on disk too, so the full picture is decoded once per
        server rather than once per process. Raise RuntimeError when the file
        can no longer be read.
        """
        try:
            stat = os.stat(file)
            key = (os.path.realpath(file), self._width, self._height)
            stamp = "|".join(
                (
                    key[0],
                    str(int(stat.st_mtime)),
                    str(stat.st_size),
                    str(self._width),
                    str(self._height),
                )
            )
            kept = self._pictures.get(key)
            if kept is not None and kept[0] == stamp:
                return kept[1]

            data = Path(file).read_bytes()
            info = png.header(data)
            if info is None:
                raise png.InvalidPng(file)

            scale = min(1.0, max(2 * self._width / info.width, 2 * self._height / info.height))
            size = (
                max(1, math.ceil(info.width * scale)),
                max(1, math.ceil(info.height * scale)),
            )
            # A smaller picture is decoded as quickly as its copy would be.
            cache = self._cache_file(file, stamp) if scale < 1.0 else None
            scaled = None if cache is None else self._cached(cache[0], size)

            if scaled is None:
                source = png.decode(data)
                scaled = (
                    source.resampled((0, 0, info.width, info.height), *size)
                    if scale < 1.0
                    else source
                )
                if cache is not None:
                    self._keep(scaled, *cache)
        except (OSError, png.InvalidPng) as error:
            msg = f'The slider CAPTCHA background "{file}" cannot be read.'
            raise RuntimeError(msg) from error

        with self._lock:
            self._pictures[key] = (stamp, scaled)

        return scaled

    def _cache_file(self, file: str, stamp: str) -> tuple[str, str] | None:
        """Where a background's scaled copy is kept, and how every copy's name of it starts.

        None without a cache directory. The name's first half stands for the
        file, its second for its version and the puzzle's size. Both are
        keyed with the secret: nobody can work out a name to plant a picture
        under.
        """
        if self._cache_directory is None:
            return None

        family = f"shieldon-slider-{_hex_mac(self._secret, os.path.realpath(file))[:24]}-"
        name = f"{family}{_hex_mac(self._secret, stamp)[:16]}.png"

        return f"{self._cache_directory.rstrip('/\\')}{os.sep}{name}", family

    @staticmethod
    def _cached(cache: str, size: tuple[int, int]) -> Canvas | None:
        """A kept copy, if it can be trusted, else None.

        Owned by this process's user (on systems with owners), a PNG and
        exactly the size the copy has, so a file left by someone else, or a
        huge one, is not decoded.
        """
        if not os.path.isfile(cache):
            return None

        try:
            owner = os.stat(cache).st_uid
            geteuid = getattr(os, "geteuid", None)
            if geteuid is not None and owner != geteuid():
                return None

            with open(cache, "rb") as handle:
                info = png.header(handle.read(33))
                if info is None or (info.width, info.height) != size:
                    return None
                handle.seek(0)
                return png.decode(handle.read())
        except (OSError, png.InvalidPng):
            return None

    @staticmethod
    def _keep(image: Canvas, cache: str, family: str) -> None:
        """Write a scaled copy, readable by this process's user alone, then drop the other copies.

        Written under a temporary name, then renamed into place, so a reader
        never meets half a file. The directory is made when missing, with
        the default mode less the umask. A failure leaves no file behind and
        only costs the next process a decode.
        """
        directory = os.path.dirname(cache)

        try:
            os.makedirs(directory, exist_ok=True)
        except OSError:
            return

        partial = f"{cache}.{secrets.token_hex(4)}"

        try:
            handle = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(handle, "wb") as out:
                out.write(png.encode(image))
            os.chmod(partial, 0o600)
            os.replace(partial, cache)
        except OSError:
            with contextlib.suppress(OSError):
                os.unlink(partial)
            return

        # Names compared as strings, never as patterns.
        with contextlib.suppress(OSError):
            for name in os.listdir(directory):
                if (
                    name.startswith(family)
                    and name.endswith(".png")
                    and name != os.path.basename(cache)
                ):
                    with contextlib.suppress(OSError):
                        os.unlink(os.path.join(directory, name))

    def _crop(self, source: Canvas) -> Canvas:
        """A background, scaled to cover the picture and cropped at a random place."""
        scale = max(self._width / source.width, self._height / source.height)
        crop_width = min(source.width, math.ceil(self._width / scale))
        crop_height = min(source.height, math.ceil(self._height / scale))

        return source.resampled(
            (
                _php.random_int(0, source.width - crop_width),
                _php.random_int(0, source.height - crop_height),
                crop_width,
                crop_height,
            ),
            self._width,
            self._height,
        )

    @staticmethod
    def _hue() -> _Rgb:
        """A random colour, neither too dark nor too pale."""
        return (
            _php.random_int(40, 220),
            _php.random_int(40, 220),
            _php.random_int(40, 220),
        )

    @staticmethod
    def _between(low: float, high: float) -> float:
        return low + (high - low) * _php.random_int(0, 1000) / 1000

    @staticmethod
    def _alpha(opacity: float) -> int:
        """The 8-bit PNG alpha GD writes for an opacity from 0 to 1.

        GD keeps 0 (opaque) to 127 (transparent) and writes
        255 - (2a + a / 64) in the PNG; the same steps are kept here.
        """
        gd = max(0, min(127, 127 - _round(127 * opacity)))
        return 255 - ((gd << 1) + (gd >> 6))

    @staticmethod
    def _mix(start: int, end: int, amount: float) -> int:
        return max(0, min(255, _round(start + (end - start) * amount)))
