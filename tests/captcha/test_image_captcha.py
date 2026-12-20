"""ImageCaptchaTest.php: the image CAPTCHA and its signed, single-use token."""

import base64
import re
from typing import Any

import pytest

from shieldon.captcha.form_options import FormOptions
from shieldon.captcha.image_captcha import ImageCaptcha
from shieldon.clock.frozen_clock import FrozenClock
from shieldon.imaging import png
from shieldon.inspection.visitor import Visitor
from shieldon.storage.in_memory_counter_store import InMemoryCounterStore

IMAGE_CAPTCHA_SECRET = "an image captcha secret of 32 b."  # noqa: S105 - a test secret
VISITOR = Visitor("192.0.2.1")


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock(1_728_000_000)


@pytest.fixture
def counters(clock: FrozenClock) -> InMemoryCounterStore:
    return InMemoryCounterStore(clock)


@pytest.fixture
def captcha(counters: InMemoryCounterStore, clock: FrozenClock) -> ImageCaptcha:
    # A one-letter alphabet makes the answer known: AAAA.
    return ImageCaptcha(IMAGE_CAPTCHA_SECRET, counters, clock, length=4, ttl=600, alphabet="A")


def image_token(html: str) -> str:
    match = re.search(r'name="shieldon_captcha_token" value="([^"]+)"', html)
    return match.group(1) if match else ""


def test_renders_a_labelled_image_and_a_signed_token(captcha: ImageCaptcha) -> None:
    html = captcha.form(VISITOR, FormOptions())

    assert (
        '<label for="shieldon-captcha-answer">Type the characters shown in the image</label>'
        in html
    )
    assert 'id="shieldon-captcha-answer" name="shieldon_captcha" type="text" dir="ltr"' in html
    assert 'alt="Distorted characters to type into the field below"' in html
    assert 'width="200" height="64"' in html
    assert re.fullmatch(r"[a-f0-9]{32}\.1728000600\.[\w-]{43}\.[\w-]{43}", image_token(html))
    assert "AAAA" not in re.sub(r'src="[^"]*"', "", html)

    match = re.search(r'src="data:image/png;base64,([^"]+)"', html)
    assert match is not None
    image = png.decode(base64.b64decode(match.group(1), validate=True))

    assert (image.width, image.height) == (200, 64)


def test_escapes_the_translated_texts(captcha: ImageCaptcha) -> None:
    html = captcha.form(
        VISITOR, FormOptions("ja", None, {"image.label": '<b>"x"</b>', "image.alt": "a&b"})
    )

    assert "&lt;b&gt;&quot;x&quot;&lt;/b&gt;" in html
    assert 'alt="a&amp;b"' in html


def test_accepts_the_right_answer_once_in_any_case_and_with_spaces(captcha: ImageCaptcha) -> None:
    token = image_token(captcha.form(VISITOR, FormOptions()))
    answer = {"shieldon_captcha": " aa AA ", "shieldon_captcha_token": token}

    assert captcha.verify(VISITOR, answer)
    assert not captcha.verify(VISITOR, answer)


def test_ignores_only_ascii_white_space(captcha: ImageCaptcha) -> None:
    # PCRE's \s without /u: a no-break space is not white space.
    token = image_token(captcha.form(VISITOR, FormOptions()))

    assert not captcha.verify(
        VISITOR, {"shieldon_captcha": "AA\u00a0AA", "shieldon_captcha_token": token}
    )


def test_spends_the_token_on_a_wrong_answer(captcha: ImageCaptcha) -> None:
    token = image_token(captcha.form(VISITOR, FormOptions()))

    assert not captcha.verify(
        VISITOR, {"shieldon_captcha": "AAAB", "shieldon_captcha_token": token}
    )
    assert not captcha.verify(
        VISITOR, {"shieldon_captcha": "AAAA", "shieldon_captcha_token": token}
    )


def test_refuses_an_answer_of_another_length(captcha: ImageCaptcha) -> None:
    token = image_token(captcha.form(VISITOR, FormOptions()))

    assert not captcha.verify(VISITOR, {"shieldon_captcha": "AAA", "shieldon_captcha_token": token})


def test_refuses_a_token_issued_to_another_ip_address_without_spending_it(
    captcha: ImageCaptcha,
) -> None:
    token = image_token(captcha.form(VISITOR, FormOptions()))
    answer = {"shieldon_captcha": "AAAA", "shieldon_captcha_token": token}

    assert not captcha.verify(Visitor("192.0.2.2"), answer)
    assert captcha.verify(VISITOR, answer)


def test_refuses_an_expired_token(captcha: ImageCaptcha, clock: FrozenClock) -> None:
    token = image_token(captcha.form(VISITOR, FormOptions()))
    clock.advance(600)

    assert not captcha.verify(
        VISITOR, {"shieldon_captcha": "AAAA", "shieldon_captcha_token": token}
    )


@pytest.mark.parametrize(
    ("ahead", "passes"),
    [
        pytest.param(ImageCaptcha.CLOCK_SKEW, True, id="the most skew allowed"),
        pytest.param(ImageCaptcha.CLOCK_SKEW + 1, False, id="one second more"),
    ],
)
def test_allows_a_few_seconds_of_clock_skew_between_servers_no_more(
    captcha: ImageCaptcha, counters: InMemoryCounterStore, ahead: int, passes: bool
) -> None:
    # Issued by a server whose clock runs ahead of this one.
    other = ImageCaptcha(
        IMAGE_CAPTCHA_SECRET,
        counters,
        FrozenClock(1_728_000_000 + ahead),
        length=4,
        ttl=600,
        alphabet="A",
    )
    token = image_token(other.form(VISITOR, FormOptions()))

    assert (
        captcha.verify(VISITOR, {"shieldon_captcha": "AAAA", "shieldon_captcha_token": token})
        is passes
    )


def test_refuses_a_token_signed_with_another_secret_or_tampered_with(
    captcha: ImageCaptcha, counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    other = ImageCaptcha("x" * 32, counters, clock, length=4, alphabet="A")
    forged = image_token(other.form(VISITOR, FormOptions()))
    token = image_token(captcha.form(VISITOR, FormOptions()))
    nonce, expires, token_mac, answer_mac = token.split(".")
    extended = ".".join((nonce, str(int(expires) + 60), token_mac, answer_mac))

    assert not captcha.verify(
        VISITOR, {"shieldon_captcha": "AAAA", "shieldon_captcha_token": forged}
    )
    assert not captcha.verify(
        VISITOR, {"shieldon_captcha": "AAAA", "shieldon_captcha_token": extended}
    )
    assert counters.get(f"shieldon:captcha:{nonce}") == 0


@pytest.mark.parametrize(
    "answer",
    [
        pytest.param({}, id="nothing"),
        pytest.param({"shieldon_captcha": "AAAA"}, id="no token"),
        pytest.param(
            {"shieldon_captcha_token": "a" * 32 + ".1728000600." + "a" * 43 + "." + "a" * 43},
            id="no answer",
        ),
        pytest.param({"shieldon_captcha": ["AAAA"], "shieldon_captcha_token": "x"}, id="array"),
        pytest.param(
            {"shieldon_captcha": "AAAA", "shieldon_captcha_token": "not a token"},
            id="malformed token",
        ),
        pytest.param(
            {
                "shieldon_captcha": "AAAA",
                "shieldon_captcha_token": "a" * 32
                + ".\uff11\uff17\uff12\uff18."
                + "a" * 43
                + "."
                + "a" * 43,
            },
            id="digits outside ASCII",
        ),
    ],
)
def test_refuses_missing_or_malformed_fields(captcha: ImageCaptcha, answer: dict[str, Any]) -> None:
    assert not captcha.verify(VISITOR, answer)


def test_draws_from_the_whole_alphabet(counters: InMemoryCounterStore, clock: FrozenClock) -> None:
    captcha = ImageCaptcha(IMAGE_CAPTCHA_SECRET, counters, clock)
    html = captcha.form(VISITOR, FormOptions())

    assert 'maxlength="12"' in html
    assert not captcha.verify(
        VISITOR, {"shieldon_captcha": "ABCDEF", "shieldon_captcha_token": image_token(html)}
    )


def test_draws_every_character_of_the_widest_and_longest_code(
    counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    captcha = ImageCaptcha(
        IMAGE_CAPTCHA_SECRET, counters, clock, length=12, width=600, height=200, alphabet=alphabet
    )

    for _ in range(3):
        assert 'width="600" height="200"' in captcha.form(VISITOR, FormOptions())


@pytest.mark.parametrize(
    "options",
    [
        pytest.param({"secret": "too short"}, id="short secret"),
        pytest.param({"length": 3}, id="short code"),
        pytest.param({"length": 13}, id="long code"),
        pytest.param({"ttl": 0}, id="no lifetime"),
        pytest.param({"width": 79}, id="too narrow"),
        pytest.param({"width": 601}, id="too wide"),
        pytest.param({"height": 29}, id="too low"),
        pytest.param({"height": 201}, id="too high"),
        pytest.param({"alphabet": "abc"}, id="lower-case alphabet"),
        pytest.param({"alphabet": ""}, id="empty alphabet"),
        pytest.param({"alphabet": "AB\n"}, id="alphabet with a new line"),
    ],
)
def test_rejects_unsafe_options(
    counters: InMemoryCounterStore, clock: FrozenClock, options: dict[str, Any]
) -> None:
    arguments: dict[str, Any] = {
        "secret": IMAGE_CAPTCHA_SECRET,
        "counters": counters,
        "clock": clock,
        **options,
    }

    with pytest.raises(ValueError, match="image CAPTCHA"):
        ImageCaptcha(**arguments)


def test_keeps_the_secret_out_of_its_representation(captcha: ImageCaptcha) -> None:
    assert IMAGE_CAPTCHA_SECRET not in repr(captcha)
