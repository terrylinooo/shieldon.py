"""SliderCaptchaTest.php: the slider puzzle, its token, drag checks, miss limit and backgrounds."""

import base64
import hashlib
import hmac
import math
import os
import re
import subprocess
import sys
import threading
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from shieldon.captcha.form_options import FormOptions
from shieldon.captcha.has_styles import HasStyles
from shieldon.captcha.slider_captcha import SliderCaptcha
from shieldon.clock.frozen_clock import FrozenClock
from shieldon.contracts.counter_store import CounterStore
from shieldon.imaging import png
from shieldon.imaging.canvas import Canvas
from shieldon.inspection.visitor import Visitor
from shieldon.storage.in_memory_counter_store import InMemoryCounterStore

SLIDER_CAPTCHA_SECRET = "a slider puzzle secret of 32 b.."  # noqa: S105 - a test secret

# The form the browser script is tested against (resources/panel/test in the PHP repository).
SLIDER_FIXTURE = Path(__file__).parent.parent / "data" / "fixtures" / "slider-form.html"

# Where the fixture's gap is.
SLIDER_FIXTURE_X = 244

SRC = Path(__file__).resolve().parents[2] / "src"

VISITOR = Visitor("192.0.2.1")


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock(1_728_000_000)


@pytest.fixture
def counters(clock: FrozenClock) -> InMemoryCounterStore:
    return InMemoryCounterStore(clock)


@pytest.fixture
def captcha(counters: InMemoryCounterStore, clock: FrozenClock) -> SliderCaptcha:
    return SliderCaptcha(SLIDER_CAPTCHA_SECRET, counters, clock)


@pytest.fixture(autouse=True)
def fresh_process() -> Iterator[None]:
    """Each test starts as a new process would, with no background decoded yet."""
    SliderCaptcha._pictures.clear()
    yield
    SliderCaptcha._pictures.clear()


def slider_token(html: str) -> str:
    match = re.search(r'name="shieldon_slider_token" value="([^"]*)"', html)
    return match.group(1) if match else ""


def slider_answer(html: str, ip: str = "192.0.2.1", secret: str = SLIDER_CAPTCHA_SECRET) -> int:
    """Where the gap is, found as only the server can: the x whose answer MAC is the token's."""
    nonce, expires, _, answer_mac = slider_token(html).split(".")
    top = re.search(r'data-max="(\d+)"', html)
    assert top is not None

    for x in range(int(top.group(1)) + 1):
        message = "\n".join(("shieldon-slider-captcha-v1", "answer", nonce, expires, ip, str(x)))
        digest = hmac.new(secret.encode(), message.encode(), hashlib.sha256).digest()
        if base64.urlsafe_b64encode(digest).rstrip(b"=").decode() == answer_mac:
            return x

    msg = "The token has no answer."
    raise AssertionError(msg)


def slider_trail(x: int, duration: int = 800, points: int = 20) -> str:
    """A drag as a hand makes it: from 0 to x, slowing down at the end, drifting a pixel or two."""
    trail = []

    for i in range(points):
        t = i / (points - 1)
        trail.append(
            ",".join(
                str(value)
                for value in (
                    _php_round(t * (duration - 50)),
                    _php_round(x * (1 - (1 - t) ** 2)),
                    _php_round(math.sin(t * 3) * 2),
                )
            )
        )

    return ";".join(trail)


def _php_round(value: float) -> int:
    return math.floor(value + 0.5) if value >= 0 else -math.floor(-value + 0.5)


def slider_input(
    html: str, x: int | None = None, duration: str | None = None, trail: str | None = None
) -> dict[str, object]:
    x = slider_answer(html) if x is None else x
    return {
        SliderCaptcha.ANSWER: str(x),
        SliderCaptcha.DURATION: "800" if duration is None else duration,
        SliderCaptcha.TRAIL: slider_trail(x) if trail is None else trail,
        SliderCaptcha.TOKEN: slider_token(html),
    }


def slider_tamper(token: str, part: int, value: str) -> str:
    parts = token.split(".")
    parts[part] = value
    return ".".join(parts)


def slider_images(html: str) -> list[bytes]:
    """The picture and the piece, decoded from their data: URIs."""
    return [
        base64.b64decode(data, validate=True)
        for data in re.findall(r'src="data:image/(?:png|jpeg);base64,([^"]+)"', html)
    ]


def slider_background(path: Path, width: int, height: int, rgb: int = 0xC81E1E) -> Path:
    """A picture of one colour in a file."""
    canvas = Canvas(width, height)
    canvas.fill(0, 0, width - 1, height - 1, ((rgb >> 16) & 0xFF, (rgb >> 8) & 0xFF, rgb & 0xFF))
    path.write_bytes(png.encode(canvas, level=1))
    return path


def slider_changed(picture: bytes) -> list[tuple[int, int, int, int]]:
    """The pixels that differ from the colour at (0, 0): red, green, blue and x."""
    image = png.decode(picture)
    base = image.get(0, 0)
    changed = []

    for y in range(image.height):
        for x in range(image.width):
            color = image.get(x, y)
            if sum(abs(color[k] - base[k]) for k in range(3)) > 12:
                changed.append((color[0], color[1], color[2], x))

    return changed


def slider_blue(html: str) -> bool:
    """Whether a rendered picture's corner is more blue than red."""
    color = png.decode(slider_images(html)[0]).get(2, 2)
    return color[2] > color[0]


def slider_other_process(file: Path, directory: Path) -> str:
    """Render the puzzle in another Python process, where nothing is kept from this one."""
    script = (
        "import sys\n"
        "from shieldon.captcha.form_options import FormOptions\n"
        "from shieldon.captcha.slider_captcha import SliderCaptcha\n"
        "from shieldon.clock.frozen_clock import FrozenClock\n"
        "from shieldon.inspection.visitor import Visitor\n"
        "from shieldon.storage.in_memory_counter_store import InMemoryCounterStore\n"
        "clock = FrozenClock(1_728_000_000)\n"
        "captcha = SliderCaptcha(sys.argv[1], InMemoryCounterStore(clock), clock,"
        " backgrounds=[sys.argv[2]], cache_directory=sys.argv[3])\n"
        "print(captcha.form(Visitor('192.0.2.1'), FormOptions()))\n"
    )
    environment = {**os.environ, "PYTHONPATH": str(SRC)}
    result = subprocess.run(  # noqa: S603 - this interpreter, fixed arguments
        [sys.executable, "-c", script, SLIDER_CAPTCHA_SECRET, str(file), str(directory)],
        capture_output=True,
        text=True,
        check=True,
        env=environment,
    )
    return result.stdout


def test_renders_the_puzzle_its_controls_and_the_answer_fields(captcha: SliderCaptcha) -> None:
    html = captcha.form(VISITOR, FormOptions(nonce="n0nce"))

    assert html.startswith(
        '<div class="shieldon-slider-captcha" data-max="252" data-submit="auto" data-hint="Drag'
        " the slider, or move it with the arrow keys and press Enter"
    )
    assert '<img class="shieldon-slider-picture" src="data:image/png;base64,' in html
    assert 'alt="A picture with a piece cut out" width="320" height="160">' in html
    assert '<img class="shieldon-slider-piece" src="data:image/png;base64,' in html
    assert 'alt="" width="68" height="160">' in html
    assert (
        '<button type="button" class="shieldon-slider-refresh" aria-label="Get a new puzzle"'
        ' title="Get a new puzzle" hidden><svg viewBox="0 0 24 24"'
    ) in html
    assert (
        '<div class="shieldon-slider-track" dir="ltr" hidden><span class="shieldon-slider-label"'
        ' dir="auto" aria-hidden="true">Drag to fit the piece</span>'
    ) in html
    assert '<div class="shieldon-slider-rail"><div class="shieldon-slider-fill"></div>' in html
    assert (
        'role="slider" tabindex="0" aria-label="Position of the piece" aria-valuemin="0"'
        ' aria-valuemax="252" aria-valuenow="0"'
    ) in html
    assert (
        '<p class="shieldon-slider-status" role="status" aria-live="polite">This check runs a'
        " script in your browser."
    ) in html
    assert (
        '<input type="hidden" name="shieldon_slider" value="">'
        '<input type="hidden" name="shieldon_slider_duration" value="">'
    ) in html
    assert re.search(
        r'name="shieldon_slider_token" value="[a-f0-9]{32}\.1728000300\.[A-Za-z0-9_-]{43}'
        r'\.[A-Za-z0-9_-]{43}"',
        html,
    )
    assert '</div><script nonce="n0nce">(function (shieldonElement) {' in html
    # The script's leading comment is left out of the page.
    assert "Shieldon slider CAPTCHA: the browser side" not in html


def test_waits_for_the_visitor_after_a_failed_try_and_uses_the_texts_it_is_given_escaped(
    captcha: SliderCaptcha,
) -> None:
    html = captcha.form(
        VISITOR,
        FormOptions(
            text={
                "slider.hint": "<b>拖動</b>",
                "slider.blocked": "<script>",
                "slider.refresh": '"換一張"',
                "slider.track": "<i>拖</i>",
            },
            retry=True,
        ),
    )

    assert 'data-submit="manual" data-hint="&lt;b&gt;拖動&lt;/b&gt;"' in html
    assert 'aria-hidden="true">&lt;i&gt;拖&lt;/i&gt;</span>' in html
    assert 'aria-label="&quot;換一張&quot;"' in html
    assert 'aria-live="polite">&lt;script&gt;</p>' in html


def test_renders_what_the_browser_script_is_tested_against(captcha: SliderCaptcha) -> None:
    # The fixture is a form rendered by the PHP class, with the script left
    # out. Comparing the markup around the random values keeps the two in step.
    def shape(html: str) -> str:
        html = re.sub(r"<script>.*</script>", "<script></script>", html, flags=re.DOTALL)
        html = re.sub(r'base64,[^"]+"', 'base64,IMAGE"', html)
        return re.sub(r'value="[a-f0-9]{32}\.[^"]+"', 'value="TOKEN"', html)

    fixture = SLIDER_FIXTURE.read_text(encoding="utf-8").strip()

    assert shape(fixture) == shape(captcha.form(VISITOR, FormOptions()))
    assert slider_answer(fixture) == SLIDER_FIXTURE_X
    assert captcha.verify(VISITOR, slider_input(fixture, SLIDER_FIXTURE_X))


def test_reads_the_pictures_gd_drew_for_the_fixture() -> None:
    picture, piece = slider_images(SLIDER_FIXTURE.read_text(encoding="utf-8"))

    assert (png.decode(picture).width, png.decode(picture).height) == (320, 160)
    assert png.decode(piece, channels=4).get(0, 0)[3] == 0


def test_accepts_the_gap_s_x_once(captcha: SliderCaptcha) -> None:
    answer = slider_input(captcha.form(VISITOR, FormOptions()))

    assert captcha.verify(VISITOR, answer)
    assert not captcha.verify(VISITOR, answer)


@pytest.mark.parametrize(
    ("off", "passes"),
    [
        pytest.param(-4, True, id="the tolerance short"),
        pytest.param(4, True, id="the tolerance beyond"),
        pytest.param(-5, False, id="a pixel more short"),
        pytest.param(5, False, id="a pixel more beyond"),
    ],
)
def test_accepts_the_piece_up_to_the_tolerance_off_no_further(
    captcha: SliderCaptcha, off: int, passes: bool
) -> None:
    html = captcha.form(VISITOR, FormOptions())

    assert captcha.verify(VISITOR, slider_input(html, slider_answer(html) + off)) is passes


def test_takes_a_tolerance_of_its_own(counters: InMemoryCounterStore, clock: FrozenClock) -> None:
    captcha = SliderCaptcha(SLIDER_CAPTCHA_SECRET, counters, clock, tolerance=1)
    html = captcha.form(VISITOR, FormOptions())
    again = captcha.form(VISITOR, FormOptions())

    assert captcha.verify(VISITOR, slider_input(html, slider_answer(html) + 1))
    assert not captcha.verify(VISITOR, slider_input(again, slider_answer(again) + 2))


def test_spends_the_token_on_a_wrong_answer_too(captcha: SliderCaptcha) -> None:
    html = captcha.form(VISITOR, FormOptions())

    assert not captcha.verify(VISITOR, slider_input(html, slider_answer(html) - 20))
    assert not captcha.verify(VISITOR, slider_input(html))


def test_spends_the_token_on_a_failed_drag_check_too(captcha: SliderCaptcha) -> None:
    html = captcha.form(VISITOR, FormOptions())

    assert not captcha.verify(VISITOR, slider_input(html, duration="10"))
    assert not captcha.verify(VISITOR, slider_input(html))


def test_refuses_an_answer_after_the_token_expires(
    captcha: SliderCaptcha, clock: FrozenClock
) -> None:
    answer = slider_input(captcha.form(VISITOR, FormOptions()))
    clock.advance(300)

    assert not captcha.verify(VISITOR, answer)


@pytest.mark.parametrize(
    ("ahead", "passes"),
    [
        pytest.param(SliderCaptcha.CLOCK_SKEW, True, id="the most skew allowed"),
        pytest.param(SliderCaptcha.CLOCK_SKEW + 1, False, id="one second more"),
    ],
)
def test_allows_a_few_seconds_of_clock_skew_between_servers_no_more(
    captcha: SliderCaptcha, counters: InMemoryCounterStore, ahead: int, passes: bool
) -> None:
    # Issued by a server whose clock runs ahead of this one.
    other = SliderCaptcha(SLIDER_CAPTCHA_SECRET, counters, FrozenClock(1_728_000_000 + ahead))

    assert captcha.verify(VISITOR, slider_input(other.form(VISITOR, FormOptions()))) is passes


def test_refuses_the_token_from_another_ip_address_without_spending_it(
    captcha: SliderCaptcha,
) -> None:
    html = captcha.form(VISITOR, FormOptions())

    assert not captcha.verify(Visitor("192.0.2.2"), slider_input(html))
    assert captcha.verify(VISITOR, slider_input(html))


@pytest.mark.parametrize(
    ("part", "value"),
    [
        pytest.param(0, "a" * 32, id="nonce"),
        pytest.param(1, "1728000299", id="expiry"),
        pytest.param(2, "A" * 43, id="token MAC"),
        pytest.param(3, "A" * 43, id="answer MAC"),
    ],
)
def test_refuses_a_token_that_was_altered_without_spending_it(
    captcha: SliderCaptcha, part: int, value: str
) -> None:
    html = captcha.form(VISITOR, FormOptions())
    answer = slider_input(html)
    tampered = slider_tamper(str(answer[SliderCaptcha.TOKEN]), part, value)

    assert not captcha.verify(VISITOR, {**answer, SliderCaptcha.TOKEN: tampered})
    assert captcha.verify(VISITOR, answer)


def _without(key: str) -> Callable[[dict[str, Any]], dict[str, Any]]:
    return lambda answer: {k: v for k, v in answer.items() if k != key}


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(_without(SliderCaptcha.ANSWER), id="no answer"),
        pytest.param(_without(SliderCaptcha.DURATION), id="no duration"),
        pytest.param(_without(SliderCaptcha.TRAIL), id="no trail"),
        pytest.param(_without(SliderCaptcha.TOKEN), id="no token"),
        pytest.param(lambda a: {**a, "shieldon_slider": [a["shieldon_slider"]]}, id="an array"),
        pytest.param(
            lambda a: {**a, "shieldon_slider": a["shieldon_slider"] + ".0"}, id="fraction"
        ),
        pytest.param(
            lambda a: {**a, "shieldon_slider": "0" + a["shieldon_slider"]}, id="a leading zero"
        ),
        pytest.param(lambda a: {**a, "shieldon_slider": "+" + a["shieldon_slider"]}, id="a sign"),
        pytest.param(
            lambda a: {**a, "shieldon_slider": a["shieldon_slider"] + "\n"}, id="a new line"
        ),
        pytest.param(lambda a: {**a, "shieldon_slider": "253"}, id="beyond the picture"),
        pytest.param(lambda a: {**a, "shieldon_slider_duration": "-800"}, id="a negative duration"),
        pytest.param(
            lambda a: {**a, "shieldon_slider_duration": "10000000"},
            id="a duration of eight digits",
        ),
        pytest.param(
            lambda a: {**a, "shieldon_slider_trail": "a,b,c;" + a["shieldon_slider_trail"]},
            id="letters in the trail",
        ),
        pytest.param(
            lambda a: {**a, "shieldon_slider_trail": a["shieldon_slider_trail"] + ";"},
            id="a trail that ends with a separator",
        ),
        pytest.param(
            lambda a: {**a, "shieldon_slider_trail": "0,0;" + a["shieldon_slider_trail"]},
            id="a point of two values",
        ),
        pytest.param(
            lambda a: {
                **a,
                "shieldon_slider_trail": slider_trail(int(a["shieldon_slider"]), 3000, 301),
            },
            id="a trail of 301 points",
        ),
        pytest.param(
            lambda a: {**a, "shieldon_slider_trail": "1" * (300 * 19 + 1)},
            id="a trail too long to match",
        ),
        pytest.param(
            lambda a: {**a, "shieldon_slider_token": a["shieldon_slider_token"] + "."},
            id="a malformed token",
        ),
        pytest.param(lambda a: {**a, "shieldon_slider_duration": "٨٠٠"}, id="digits outside ASCII"),
    ],
)
def test_refuses_malformed_or_oversized_answers_before_writing_the_store(
    captcha: SliderCaptcha, change: Callable[[dict[str, Any]], dict[str, object]]
) -> None:
    html = captcha.form(VISITOR, FormOptions())
    answer = slider_input(html)

    assert not captcha.verify(VISITOR, change(answer))
    assert captcha.verify(VISITOR, answer)


def test_takes_the_longest_trail_the_script_may_send(captcha: SliderCaptcha) -> None:
    html = captcha.form(VISITOR, FormOptions())
    x = slider_answer(html)

    assert captcha.verify(VISITOR, slider_input(html, x, "5000", slider_trail(x, 5000, 300)))


@pytest.mark.parametrize(
    ("duration", "passes"),
    [
        pytest.param("300", True, id="the shortest"),
        pytest.param("299", False, id="a little too short"),
        pytest.param("300000", True, id="as long as the token lasts"),
        pytest.param("300001", False, id="longer than the token"),
    ],
)
def test_checks_how_long_the_drag_took(captcha: SliderCaptcha, duration: str, passes: bool) -> None:
    html = captcha.form(VISITOR, FormOptions())
    x = slider_answer(html)

    assert (
        captcha.verify(VISITOR, slider_input(html, x, duration, slider_trail(x, int(duration))))
        is passes
    )


def test_takes_a_minimum_duration_of_its_own_or_none(
    counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    captcha = SliderCaptcha(SLIDER_CAPTCHA_SECRET, counters, clock, min_duration=0)
    html = captcha.form(VISITOR, FormOptions())
    x = slider_answer(html)

    assert captcha.verify(VISITOR, slider_input(html, x, "60", slider_trail(x, 60, 5)))


def _even(x: int, drift: Callable[[int], int]) -> str:
    return ";".join(f"{i * 100},{i * (x // 4)},{drift(i)}" for i in range(5))


@pytest.mark.parametrize(
    ("trail", "passes"),
    [
        pytest.param(lambda x: slider_trail(x, 800, 5), True, id="five points"),
        pytest.param(lambda x: slider_trail(x, 800, 4), False, id="four points"),
        pytest.param(
            lambda x: f"0,0,0;100,10,1;90,20,1;200,40,0;300,{x},0", False, id="time that goes back"
        ),
        pytest.param(
            lambda x: f"0,0,0;100,10,1;100,12,1;200,40,0;300,{x},0",
            True,
            id="points at the same time",
        ),
        pytest.param(
            lambda x: f"5,0,0;5,10,1;5,20,1;5,40,0;5,{x},0", False, id="all at the same time"
        ),
        pytest.param(
            lambda x: f"0,0,0;100,10,1;200,20,1;300,40,0;801,{x},0",
            False,
            id="longer than the duration",
        ),
        pytest.param(lambda x: slider_trail(x - 5), False, id="ending elsewhere"),
        pytest.param(lambda x: slider_trail(x - 4), True, id="ending within the tolerance"),
        # Even steps that end within the tolerance of the answer.
        pytest.param(
            lambda x: _even(x, lambda _: 0), False, id="a ruler-straight line at an even speed"
        ),
        pytest.param(
            lambda x: f"0,0,0;100,10,0;200,30,0;300,60,0;400,{x},0",
            True,
            id="a straight line at an uneven speed",
        ),
        pytest.param(
            lambda x: _even(x, lambda i: 1 if i == 2 else 0), True, id="an even speed that drifts"
        ),
        pytest.param(
            lambda x: _even(x, lambda i: -1 if i == 0 else 0), True, id="drift only at the start"
        ),
    ],
)
def test_checks_the_trail_of_a_pointer_drag(
    captcha: SliderCaptcha, trail: Callable[[int], str], passes: bool
) -> None:
    html = captcha.form(VISITOR, FormOptions())
    x = slider_answer(html)

    assert captcha.verify(VISITOR, slider_input(html, x, "800", trail(x))) is passes


@pytest.mark.parametrize(
    ("duration", "passes"),
    [pytest.param("1500", True, id="slow enough"), pytest.param("120", False, id="too fast")],
)
def test_takes_a_keyboard_answer_without_a_trail_checking_only_the_duration(
    captcha: SliderCaptcha, duration: str, passes: bool
) -> None:
    html = captcha.form(VISITOR, FormOptions())

    assert (
        captcha.verify(VISITOR, slider_input(html, duration=duration, trail=SliderCaptcha.KEYBOARD))
        is passes
    )


def test_draws_a_png_picture_and_piece_of_the_configured_size(
    counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    captcha = SliderCaptcha(
        SLIDER_CAPTCHA_SECRET, counters, clock, width=400, height=200, piece_size=60
    )
    picture, piece = slider_images(captcha.form(VISITOR, FormOptions()))
    picture_info, piece_info = png.header(picture), png.header(piece)

    assert picture_info is not None
    assert piece_info is not None
    assert (picture_info.width, picture_info.height) == (400, 200)
    # A side of 60, a tab of 12 and 4 pixels of padding on each side.
    assert (piece_info.width, piece_info.height) == (80, 200)
    assert len(picture) < 20_000

    image = png.decode(piece, channels=4)
    # The corners of the piece's column are transparent.
    assert image.get(0, 0)[3] == 0
    assert image.get(79, 199)[3] == 0


def test_keeps_the_gap_clear_of_the_start_and_the_right_edge_and_the_piece_within_the_picture(
    captcha: SliderCaptcha,
) -> None:
    for _ in range(40):
        html = captcha.form(VISITOR, FormOptions())
        x = slider_answer(html)
        piece = png.decode(slider_images(html)[1], channels=4)
        rows = [
            row for row in range(160) if any(piece.get(column, row)[3] > 0 for column in range(68))
        ]
        edge = [row for row in range(160) if piece.get(0, row)[3] > 0]

        # 68 is the piece's column: the gap is beyond a piece's width from
        # the start and ends inside the picture.
        assert 78 <= x <= 320 - 68 - 4
        assert min(rows) >= 4
        assert max(rows) <= 160 - 4
        assert max(rows) - min(rows) < 68
        # The outline stays inside the column, so nothing of it is cut off
        # at the picture's left edge where the piece starts.
        assert edge == []


@pytest.mark.parametrize(
    ("width", "height"),
    [
        pytest.param(1200, 300, id="larger and wider"),
        pytest.param(100, 300, id="smaller and taller"),
    ],
)
def test_cuts_the_puzzle_from_a_background_file_cropped_to_cover_the_picture(
    tmp_path: Path,
    counters: InMemoryCounterStore,
    clock: FrozenClock,
    width: int,
    height: int,
) -> None:
    file = slider_background(tmp_path / "slider.png", width, height, 0xC81E1E)
    captcha = SliderCaptcha(SLIDER_CAPTCHA_SECRET, counters, clock, backgrounds=[file])
    html = captcha.form(VISITOR, FormOptions())
    picture = png.decode(slider_images(html)[0])
    corner = picture.get(319, 159)

    assert (picture.width, picture.height) == (320, 160)
    # The file's red, give or take the 256-colour palette.
    assert corner[0] > 185
    assert corner[1] < 45
    assert captcha.verify(VISITOR, slider_input(html))


@pytest.mark.parametrize(
    "file",
    [
        pytest.param("/nonexistent/picture.png", id="missing"),
        pytest.param(str(Path(__file__).parent), id="a directory"),
        pytest.param(__file__, id="not a picture"),
    ],
)
def test_refuses_background_files_it_cannot_use(
    counters: InMemoryCounterStore, clock: FrozenClock, file: str
) -> None:
    with pytest.raises(ValueError, match=r"must be a readable PNG file\.$"):
        SliderCaptcha(SLIDER_CAPTCHA_SECRET, counters, clock, backgrounds=[file])


def test_refuses_a_background_it_cannot_read(
    tmp_path: Path, counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    file = slider_background(tmp_path / "locked.png", 400, 200)
    file.chmod(0)

    try:
        if os.access(file, os.R_OK):  # root reads anything
            pytest.skip("Taking read access away takes a user other than root.")
        with pytest.raises(ValueError, match=r"must be a readable PNG file\.$"):
            SliderCaptcha(SLIDER_CAPTCHA_SECRET, counters, clock, backgrounds=[file])
    finally:
        file.chmod(0o600)


def test_names_the_background_file_it_cannot_use(
    counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    message = (
        'The slider CAPTCHA background "/nonexistent/picture.png" must be a readable PNG file.'
    )

    with pytest.raises(ValueError, match="^" + re.escape(message) + "$"):
        SliderCaptcha(
            SLIDER_CAPTCHA_SECRET, counters, clock, backgrounds=["/nonexistent/picture.png"]
        )


def test_refuses_one_string_for_the_list_of_backgrounds(
    counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    with pytest.raises(TypeError, match="not one string"):
        SliderCaptcha(SLIDER_CAPTCHA_SECRET, counters, clock, backgrounds="picture.png")


@pytest.mark.parametrize(
    ("options", "message"),
    [
        pytest.param(
            {"secret": "s" * 15},
            "The slider CAPTCHA secret must be at least 16 bytes long.",
            id="a short secret",
        ),
        pytest.param(
            {"width": 199},
            "The slider CAPTCHA must be 200 to 640 pixels wide and 100 to 400 high, 199x160 given.",
            id="too narrow",
        ),
        pytest.param(
            {"width": 641},
            "The slider CAPTCHA must be 200 to 640 pixels wide and 100 to 400 high, 641x160 given.",
            id="too wide",
        ),
        pytest.param(
            {"height": 99},
            "The slider CAPTCHA must be 200 to 640 pixels wide and 100 to 400 high, 320x99 given.",
            id="too low",
        ),
        pytest.param(
            {"height": 401},
            "The slider CAPTCHA must be 200 to 640 pixels wide and 100 to 400 high, 320x401 given.",
            id="too high",
        ),
        pytest.param(
            {"piece_size": 29},
            "The slider CAPTCHA piece size must be between 30 and 80 pixels, 29 given.",
            id="a small piece",
        ),
        pytest.param(
            {"piece_size": 81},
            "The slider CAPTCHA piece size must be between 30 and 80 pixels, 81 given.",
            id="a large piece",
        ),
        pytest.param(
            {"width": 200, "piece_size": 50},
            "The slider CAPTCHA piece of 50 pixels needs a picture at least 224x76.",
            id="a piece too wide for the picture",
        ),
        pytest.param(
            {"height": 100, "piece_size": 80},
            "The slider CAPTCHA piece of 80 pixels needs a picture at least 332x112.",
            id="a piece too high for the picture",
        ),
        pytest.param(
            {"tolerance": 6},
            "The slider CAPTCHA would let a blind guess pass 7.6% of the time (a tolerance of 6"
            " pixels over 171 positions); at most 6% is allowed: lower the tolerance, or widen"
            " the picture or shrink the piece.",
            id="blind guesses passing too often",
        ),
        pytest.param(
            {"width": 200, "height": 100, "piece_size": 30, "tolerance": 10},
            "The slider CAPTCHA would let a blind guess pass 21.2% of the time (a tolerance of"
            " 10 pixels over 99 positions); at most 6% is allowed: lower the tolerance, or widen"
            " the picture or shrink the piece.",
            id="a small picture with a large tolerance",
        ),
        pytest.param(
            {"max_misses": -1},
            "The slider CAPTCHA miss limit must be between 0 (off) and 100, -1 given.",
            id="a negative miss limit",
        ),
        pytest.param(
            {"max_misses": 101},
            "The slider CAPTCHA miss limit must be between 0 (off) and 100, 101 given.",
            id="too many misses allowed",
        ),
        pytest.param(
            {"miss_window": 59},
            "The slider CAPTCHA miss window must be between 60 and 86400 seconds, 59 given.",
            id="a short miss window",
        ),
        pytest.param(
            {"miss_window": 86401},
            "The slider CAPTCHA miss window must be between 60 and 86400 seconds, 86401 given.",
            id="a long miss window",
        ),
        pytest.param(
            {"cache_directory": ""},
            "The slider CAPTCHA cache directory must be a path, or null for none.",
            id="an empty cache directory",
        ),
        pytest.param(
            {"ipv6_prefix": 0},
            "The slider CAPTCHA IPv6 prefix must be between 1 and 128 bits, 0 given.",
            id="no IPv6 prefix",
        ),
        pytest.param(
            {"ipv6_prefix": 129},
            "The slider CAPTCHA IPv6 prefix must be between 1 and 128 bits, 129 given.",
            id="a long IPv6 prefix",
        ),
        pytest.param(
            {"tolerance": 0},
            "The slider CAPTCHA tolerance must be between 1 and 10 pixels, 0 given.",
            id="no tolerance",
        ),
        pytest.param(
            {"tolerance": 11},
            "The slider CAPTCHA tolerance must be between 1 and 10 pixels, 11 given.",
            id="too much tolerance",
        ),
        pytest.param(
            {"ttl": 0},
            "The slider CAPTCHA lifetime must be at least one second, 0 given.",
            id="no lifetime",
        ),
        pytest.param(
            {"min_duration": -1},
            "The slider CAPTCHA minimum duration must be between 0 and 5000 milliseconds and"
            " shorter than the lifetime, -1 given.",
            id="a negative minimum duration",
        ),
        pytest.param(
            {"min_duration": 5001},
            "The slider CAPTCHA minimum duration must be between 0 and 5000 milliseconds and"
            " shorter than the lifetime, 5001 given.",
            id="a long minimum duration",
        ),
        pytest.param(
            {"ttl": 1, "min_duration": 1000},
            "The slider CAPTCHA minimum duration must be between 0 and 5000 milliseconds and"
            " shorter than the lifetime, 1000 given.",
            id="a minimum duration as long as the lifetime",
        ),
    ],
)
def test_checks_its_options(
    counters: InMemoryCounterStore, clock: FrozenClock, options: dict[str, Any], message: str
) -> None:
    arguments: dict[str, Any] = {
        "secret": SLIDER_CAPTCHA_SECRET,
        "counters": counters,
        "clock": clock,
        **options,
    }

    with pytest.raises(ValueError, match="^" + re.escape(message) + "$"):
        SliderCaptcha(**arguments)


@pytest.mark.parametrize(
    ("width", "height", "piece_size"),
    [
        # The smallest needs a smaller tolerance to stay within MAX_BLIND_RATE.
        pytest.param(200, 100, 30, id="smallest"),
        pytest.param(640, 400, 80, id="largest"),
    ],
)
def test_takes_the_smallest_and_largest_sizes(
    counters: InMemoryCounterStore, clock: FrozenClock, width: int, height: int, piece_size: int
) -> None:
    captcha = SliderCaptcha(
        SLIDER_CAPTCHA_SECRET,
        counters,
        clock,
        width=width,
        height=height,
        piece_size=piece_size,
        tolerance=2,
    )
    html = captcha.form(VISITOR, FormOptions())

    assert captcha.verify(VISITOR, slider_input(html))


def test_ships_its_styles_for_the_page_s_head(captcha: SliderCaptcha) -> None:
    assert isinstance(captcha, HasStyles)
    styles = captcha.styles()
    assert ".shieldon-slider-piece" in styles
    assert "prefers-reduced-motion" in styles
    assert "touch-action: none" in styles
    assert "</style" not in styles


@pytest.mark.parametrize(
    "content",
    [
        pytest.param(None, id="missing"),
        pytest.param(b"a { color: red } </STYLE>", id="ending the element early"),
        pytest.param(b"\xff", id="not UTF-8"),
    ],
)
def test_refuses_a_stylesheet_that_is_missing_or_ends_its_element_early(
    captcha: SliderCaptcha, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, content: bytes | None
) -> None:
    sheet = tmp_path / "slider.css"
    if content is not None:
        sheet.write_bytes(content)
    monkeypatch.setattr(SliderCaptcha, "STYLESHEET", sheet)

    with pytest.raises(RuntimeError, match="missing or ends its <style> element early"):
        captcha.styles()


def test_cuts_a_fainter_decoy_of_another_shape_right_of_the_gap_never_left_of_it(
    tmp_path: Path, counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    file = slider_background(tmp_path / "plain.png", 320, 160)
    # At the defaults the gap is at 78 to 248 and its column is 68 wide: a
    # gap up to 176 leaves room for a decoy on its right.
    seen = {"decoy": 0, "none": 0}
    captcha = SliderCaptcha(SLIDER_CAPTCHA_SECRET, counters, clock, backgrounds=[file])

    for _ in range(60):
        if min(seen.values()) >= 2:
            break
        html = captcha.form(VISITOR, FormOptions())
        x = slider_answer(html)
        columns = [pixel[3] for pixel in slider_changed(slider_images(html)[0])]
        right = len([column for column in columns if column >= x + 68 + 16])

        # Nothing left of the gap's column; right of it, the decoy whenever
        # it fits (it covers about 2,700 pixels, less its faint edges).
        assert min(columns) >= x - 16

        if x <= 176:
            assert right > 1_500
            seen["decoy"] += 1
        else:
            assert right == 0
            seen["none"] += 1

    assert min(seen.values()) >= 2


def test_shades_the_gap_differently_on_every_render(
    tmp_path: Path, counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    file = slider_background(tmp_path / "plain.png", 320, 160)

    def average(picture: bytes) -> str:
        changed = slider_changed(picture)
        return ",".join(
            f"{sum(pixel[k] for pixel in changed) / len(changed):.1f}" for k in range(3)
        )

    captcha = SliderCaptcha(
        SLIDER_CAPTCHA_SECRET, counters, clock, width=224, tolerance=1, backgrounds=[file]
    )
    looks = {average(slider_images(captcha.form(VISITOR, FormOptions()))[0]) for _ in range(4)}

    # Four renders of the same picture: never twice the same mean colour.
    assert len(looks) == 4


def test_sends_a_photo_as_png_and_a_drawn_picture_always(
    tmp_path: Path, captcha: SliderCaptcha, counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    # The Python port has no JPEG encoder: a photo goes as a 256-colour PNG,
    # as PHP sends it where GD has no JPEG.
    file = slider_background(tmp_path / "photo.png", 640, 320)
    photo = SliderCaptcha(SLIDER_CAPTCHA_SECRET, counters, clock, backgrounds=[file]).form(
        VISITOR, FormOptions()
    )

    assert 'src="data:image/png;base64,' in photo
    assert '<img class="shieldon-slider-picture" src="data:image/png;base64,' in captcha.form(
        VISITOR, FormOptions()
    )


def test_keeps_no_scaled_copy_on_disk_without_a_cache_directory(
    tmp_path: Path, counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    file = slider_background(tmp_path / "large.png", 2000, 1000)
    before = sorted(tmp_path.iterdir())
    captcha = SliderCaptcha(SLIDER_CAPTCHA_SECRET, counters, clock, backgrounds=[file])
    html = captcha.form(VISITOR, FormOptions())
    info = png.header(slider_images(html)[0])

    assert sorted(tmp_path.iterdir()) == before
    assert info is not None
    assert (info.width, info.height) == (320, 160)


@pytest.fixture
def cache_directory(tmp_path: Path) -> Path:
    """A fresh directory for scaled copies."""
    directory = tmp_path / "cache"
    directory.mkdir(mode=0o700)
    return directory


def _blue(path: Path, width: int, height: int) -> None:
    canvas = Canvas(width, height)
    canvas.fill(0, 0, width - 1, height - 1, (0x1E, 0x1E, 0xC8))
    path.write_bytes(png.encode(canvas, level=1))


def test_keeps_a_large_background_s_scaled_copy_in_the_cache_directory_for_the_user_alone(
    tmp_path: Path, cache_directory: Path, counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    file = slider_background(tmp_path / "large.png", 2000, 1000)
    captcha = SliderCaptcha(
        SLIDER_CAPTCHA_SECRET,
        counters,
        clock,
        backgrounds=[file],
        cache_directory=f"{cache_directory}/",
    )
    html = captcha.form(VISITOR, FormOptions())
    copies = sorted(cache_directory.iterdir())

    # Twice the picture's size covers 2000x1000 at 640x320.
    assert len(copies) == 1
    assert re.fullmatch(r"shieldon-slider-[a-f0-9]{24}-[a-f0-9]{16}\.png", copies[0].name)
    info = png.header(copies[0].read_bytes())
    assert info is not None
    assert (info.width, info.height) == (640, 320)
    assert copies[0].stat().st_mode & 0o777 == 0o600
    assert captcha.verify(VISITOR, slider_input(html))

    # Another process takes the copy rather than the file: a blue copy shows
    # through a red picture.
    _blue(copies[0], 640, 320)

    assert slider_blue(slider_other_process(file, cache_directory))


@pytest.mark.parametrize(
    ("width", "height"),
    [pytest.param(4000, 2000, id="larger"), pytest.param(641, 320, id="a pixel off")],
)
def test_ignores_a_copy_that_is_not_the_size_of_a_scaled_copy_and_writes_it_again(
    tmp_path: Path,
    cache_directory: Path,
    counters: InMemoryCounterStore,
    clock: FrozenClock,
    width: int,
    height: int,
) -> None:
    file = slider_background(tmp_path / "large.png", 2000, 1000)
    SliderCaptcha(
        SLIDER_CAPTCHA_SECRET, counters, clock, backgrounds=[file], cache_directory=cache_directory
    ).form(VISITOR, FormOptions())
    [copy] = list(cache_directory.iterdir())
    _blue(copy, width, height)
    SliderCaptcha._pictures.clear()

    html = SliderCaptcha(
        SLIDER_CAPTCHA_SECRET, counters, clock, backgrounds=[file], cache_directory=cache_directory
    ).form(VISITOR, FormOptions())
    info = png.header(copy.read_bytes())

    assert not slider_blue(html)
    assert info is not None
    assert (info.width, info.height) == (640, 320)


def test_ignores_a_copy_another_user_owns(
    tmp_path: Path,
    cache_directory: Path,
    counters: InMemoryCounterStore,
    clock: FrozenClock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    file = slider_background(tmp_path / "large.png", 2000, 1000)
    SliderCaptcha(
        SLIDER_CAPTCHA_SECRET, counters, clock, backgrounds=[file], cache_directory=cache_directory
    ).form(VISITOR, FormOptions())
    [copy] = list(cache_directory.iterdir())
    _blue(copy, 640, 320)
    SliderCaptcha._pictures.clear()
    # The copy belongs to someone else when this process runs as another user.
    monkeypatch.setattr(os, "geteuid", lambda: copy.stat().st_uid + 1, raising=False)

    html = SliderCaptcha(
        SLIDER_CAPTCHA_SECRET, counters, clock, backgrounds=[file], cache_directory=cache_directory
    ).form(VISITOR, FormOptions())

    assert not slider_blue(html)


def test_makes_a_missing_cache_directory_and_replaces_the_copy_for_another_size(
    tmp_path: Path, counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    file = slider_background(tmp_path / "large.png", 2000, 1000)
    # "[x]" would be a pattern to glob(): names are compared as strings.
    directory = tmp_path / "[x]" / "slider"
    umask = os.umask(0o022)

    try:
        SliderCaptcha(
            SLIDER_CAPTCHA_SECRET, counters, clock, backgrounds=[file], cache_directory=directory
        ).form(VISITOR, FormOptions())
        first = sorted(path.name for path in directory.iterdir())
        # The same file for a wider puzzle.
        SliderCaptcha(
            SLIDER_CAPTCHA_SECRET,
            counters,
            clock,
            width=400,
            backgrounds=[file],
            cache_directory=directory,
        ).form(VISITOR, FormOptions())
        second = sorted(path.name for path in directory.iterdir())
        mode = directory.stat().st_mode & 0o777
    finally:
        os.umask(umask)

    # The default mode less the umask, as a file cache makes its own.
    assert mode == 0o755
    assert len(first) == 1
    assert len(second) == 1
    assert second != first


def test_replaces_the_copy_of_a_background_s_older_version(
    tmp_path: Path, cache_directory: Path, counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    file = slider_background(tmp_path / "large.png", 2000, 1000)
    captcha = SliderCaptcha(
        SLIDER_CAPTCHA_SECRET, counters, clock, backgrounds=[file], cache_directory=cache_directory
    )
    captcha.form(VISITOR, FormOptions())
    old = sorted(path.name for path in cache_directory.iterdir())

    # A new version of the picture, of another colour.
    _blue(file, 2000, 1000)
    stamp = file.stat().st_mtime + 10
    os.utime(file, (stamp, stamp))

    html = captcha.form(VISITOR, FormOptions())
    new = sorted(path.name for path in cache_directory.iterdir())

    assert slider_blue(html)
    assert len(new) == 1
    assert new != old
    # The file's half of the name stays; its version's changes.
    assert new[0][:41] == old[0][:41]


def test_keeps_one_picture_per_background_and_size_in_memory(
    tmp_path: Path, counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    SliderCaptcha._pictures.clear()
    file = slider_background(tmp_path / "large.png", 2000, 1000)
    captcha = SliderCaptcha(SLIDER_CAPTCHA_SECRET, counters, clock, backgrounds=[file])
    captcha.form(VISITOR, FormOptions())

    # Each new version replaces the one before it rather than piling up.
    for step in (10, 20):
        _blue(file, 2000, 1000)
        stamp = file.stat().st_mtime + step
        os.utime(file, (stamp, stamp))
        html = captcha.form(VISITOR, FormOptions())
        assert slider_blue(html)

    assert list(SliderCaptcha._pictures) == [(os.path.realpath(file), 320, 160)]


def test_has_no_instance_dictionary() -> None:
    # HasStyles declares empty __slots__, so the driver's own __slots__ hold.
    assert SliderCaptcha.__dictoffset__ == 0


def test_refuses_a_background_too_large_to_decode_from_its_header_alone(
    tmp_path: Path, counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    # A PNG header that says 4,001 x 3,000 pixels, with no picture after it.
    header = (4001).to_bytes(4) + (3000).to_bytes(4) + bytes((8, 2, 0, 0, 0))
    crc = __import__("zlib").crc32(b"IHDR" + header).to_bytes(4)
    file = tmp_path / "huge.png"
    file.write_bytes(png.SIGNATURE + (13).to_bytes(4) + b"IHDR" + header + crc)

    with pytest.raises(ValueError, match="is 4001x3000 pixels; at most 12 megapixels are taken"):
        SliderCaptcha(SLIDER_CAPTCHA_SECRET, counters, clock, backgrounds=[file])


def test_refuses_a_background_that_can_no_longer_be_read(
    tmp_path: Path, counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    file = slider_background(tmp_path / "gone.png", 400, 200)
    captcha = SliderCaptcha(SLIDER_CAPTCHA_SECRET, counters, clock, backgrounds=[file])
    file.unlink()

    with pytest.raises(RuntimeError, match=r'background ".*gone\.png" cannot be read\.'):
        captcha.form(VISITOR, FormOptions())


def test_refuses_a_background_whose_body_is_corrupt(
    tmp_path: Path, counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    file = slider_background(tmp_path / "torn.png", 400, 200)
    captcha = SliderCaptcha(SLIDER_CAPTCHA_SECRET, counters, clock, backgrounds=[file])
    file.write_bytes(file.read_bytes()[:40])

    with pytest.raises(RuntimeError, match=r"cannot be read\."):
        captcha.form(VISITOR, FormOptions())

    file.write_bytes(b"not a picture at all, any more")

    with pytest.raises(RuntimeError, match=r"cannot be read\."):
        captcha.form(VISITOR, FormOptions())


def test_locks_a_client_out_after_three_misses_until_the_window_has_passed(
    captcha: SliderCaptcha, clock: FrozenClock
) -> None:
    # Issued before the misses, answered right after them.
    early = captcha.form(VISITOR, FormOptions())

    for _ in range(3):
        html = captcha.form(VISITOR, FormOptions())
        assert not captcha.verify(VISITOR, slider_input(html, slider_answer(html) - 20))

    assert not captcha.verify(VISITOR, slider_input(early))
    assert captcha.form(VISITOR, FormOptions(text={"slider.locked": "<請稍候>"})) == (
        '<div class="shieldon-slider-captcha" data-locked="true"><p class="shieldon-slider-status"'
        ' role="status" aria-live="polite">&lt;請稍候&gt;</p></div>'
    )
    assert "Too many wrong tries." in captcha.form(VISITOR, FormOptions())
    # Other clients are not locked out.
    assert "shieldon_slider_token" in captcha.form(Visitor("192.0.2.2"), FormOptions())

    clock.advance(600)
    html = captcha.form(VISITOR, FormOptions())

    assert captcha.verify(VISITOR, slider_input(html))


@pytest.mark.parametrize(
    ("window", "minutes"),
    [
        pytest.param(60, "1", id="one minute"),
        pytest.param(61, "2", id="a part of a minute more"),
        pytest.param(600, "10", id="the default"),
    ],
)
def test_says_how_long_to_wait_at_most_in_minutes_rounded_up_from_the_window(
    counters: InMemoryCounterStore, clock: FrozenClock, window: int, minutes: str
) -> None:
    captcha = SliderCaptcha(
        SLIDER_CAPTCHA_SECRET, counters, clock, max_misses=1, miss_window=window
    )
    html = captcha.form(VISITOR, FormOptions())
    captcha.verify(VISITOR, slider_input(html, slider_answer(html) - 20))

    assert (
        f"Too many wrong tries. Please wait up to {minutes} min, then reload the page."
        in captcha.form(VISITOR, FormOptions())
    )
    assert f"請等候最多 {minutes} 分鐘。" in captcha.form(
        VISITOR, FormOptions(text={"slider.locked": "請等候最多 :minutes 分鐘。"})
    )


def test_turns_the_miss_limit_off_at_0_leaving_the_store_alone(
    counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    captcha = SliderCaptcha(SLIDER_CAPTCHA_SECRET, counters, clock, max_misses=0)

    for _ in range(20):
        html = captcha.form(VISITOR, FormOptions())
        assert not captcha.verify(VISITOR, slider_input(html, slider_answer(html) - 20))

    html = captcha.form(VISITOR, FormOptions())

    assert "shieldon_slider_token" in html
    assert counters.get("shieldon:captcha:slider:misses:192.0.2.1") == 0
    assert captcha.verify(VISITOR, slider_input(html))


class _InterleavingStore:
    """A store whose increments wait until every request made the same one.

    As concurrent requests interleave: every request makes its first call
    before any makes its second.
    """

    def __init__(self, inner: CounterStore, requests: int) -> None:
        self._inner = inner
        self.barrier: threading.Barrier | None = None
        self._requests = requests

    def increment(self, key: str, ttl: int) -> int:
        value = self._inner.increment(key, ttl)
        if self.barrier is not None:
            self.barrier.wait(timeout=10)
        return value

    def get(self, key: str) -> int:
        return self._inner.get(key)

    def forget(self, key: str) -> None:
        self._inner.forget(key)

    def touch(self, pool: str, member: str, ttl: int) -> int:
        return self._inner.touch(pool, member, ttl)

    def forget_pool(self, pool: str) -> None:
        self._inner.forget_pool(pool)


def test_counts_answers_posted_at_once_as_they_arrive_not_after_their_verdicts(
    counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    store = _InterleavingStore(counters, 10)
    captcha = SliderCaptcha(SLIDER_CAPTCHA_SECRET, store, clock)
    # A script fetches ten puzzles, then posts ten answers at once; all ten
    # are right, to show how many are looked at.
    answers = [slider_input(captcha.form(VISITOR, FormOptions())) for _ in range(10)]
    store.barrier = threading.Barrier(10)
    results: list[bool] = []
    lock = threading.Lock()

    def request(answer: dict[str, object]) -> None:
        passed = captcha.verify(VISITOR, answer)
        with lock:
            results.append(passed)

    threads = [threading.Thread(target=request, args=(answer,)) for answer in answers]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)

    # Three tries were reserved before any verdict; the other seven were
    # refused unseen.
    assert len(results) == 10
    assert sum(results) == 3


def test_does_not_count_a_spent_token_sent_again_as_a_reload_of_the_failed_page_sends_it(
    captcha: SliderCaptcha, counters: InMemoryCounterStore
) -> None:
    html = captcha.form(VISITOR, FormOptions())
    answer = slider_input(html, slider_answer(html) - 20)

    for _ in range(5):
        assert not captcha.verify(VISITOR, answer)

    # One miss, the first post's; not five, which would lock the visitor out.
    assert counters.get("shieldon:captcha:slider:misses:192.0.2.1") == 1
    assert "shieldon_slider_token" in captcha.form(VISITOR, FormOptions())


def test_counts_a_failed_drag_check_as_a_miss_and_a_pass_clears_the_count(
    captcha: SliderCaptcha,
) -> None:
    def miss() -> None:
        html = captcha.form(VISITOR, FormOptions())
        captcha.verify(VISITOR, slider_input(html, duration="10"))

    miss()
    miss()
    html = captcha.form(VISITOR, FormOptions())
    assert captcha.verify(VISITOR, slider_input(html))

    miss()
    miss()
    html = captcha.form(VISITOR, FormOptions())
    assert captcha.verify(VISITOR, slider_input(html))


def test_counts_only_answers_with_an_authentic_token_so_nobody_can_lock_out_another_address(
    captcha: SliderCaptcha,
) -> None:
    for _ in range(10):
        html = captcha.form(VISITOR, FormOptions())
        answer = slider_input(html, slider_answer(html) - 20)
        tampered = slider_tamper(str(answer[SliderCaptcha.TOKEN]), 3, "A" * 43)
        captcha.verify(VISITOR, {**answer, SliderCaptcha.TOKEN: tampered})
        # Another address sending this visitor's tokens.
        captcha.verify(Visitor("192.0.2.99"), answer)

    html = captcha.form(VISITOR, FormOptions())

    assert captcha.verify(VISITOR, slider_input(html))


def test_counts_an_ipv6_network_as_one_client_by_the_prefix_it_is_given(
    counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    captcha = SliderCaptcha(
        SLIDER_CAPTCHA_SECRET, counters, clock, max_misses=2, miss_window=60, ipv6_prefix=64
    )

    def miss(ip: str) -> None:
        html = captcha.form(Visitor(ip), FormOptions())
        captcha.verify(Visitor(ip), slider_input(html, slider_answer(html, ip) - 20))

    miss("2001:db8::1")
    miss("2001:db8::2")

    assert 'data-locked="true"' in captcha.form(Visitor("2001:db8::3"), FormOptions())
    assert "shieldon_slider_token" in captcha.form(Visitor("2001:db8:0:1::1"), FormOptions())

    clock.advance(60)

    assert "shieldon_slider_token" in captcha.form(Visitor("2001:db8::3"), FormOptions())


def test_keeps_the_secret_out_of_its_representation(captcha: SliderCaptcha) -> None:
    assert SLIDER_CAPTCHA_SECRET not in repr(captcha)
