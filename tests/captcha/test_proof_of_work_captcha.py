"""ProofOfWorkCaptchaTest.php: the proof-of-work check and its signed, single-use token."""

import hashlib
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from shieldon.captcha.form_options import FormOptions
from shieldon.captcha.proof_of_work_captcha import ProofOfWorkCaptcha
from shieldon.clock.frozen_clock import FrozenClock
from shieldon.inspection.visitor import Visitor
from shieldon.storage.in_memory_counter_store import InMemoryCounterStore

POW_CAPTCHA_SECRET = "a proof-of-work secret of 32 b.."  # noqa: S105 - a test secret

# The form the browser script is tested against (resources/panel/test in the PHP repository).
POW_FIXTURE = Path(__file__).parent.parent / "data" / "fixtures" / "proof-of-work-form.html"

VISITOR = Visitor("192.0.2.1")


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock(1_728_000_000)


@pytest.fixture
def counters(clock: FrozenClock) -> InMemoryCounterStore:
    return InMemoryCounterStore(clock)


@pytest.fixture
def captcha(counters: InMemoryCounterStore, clock: FrozenClock) -> ProofOfWorkCaptcha:
    # The lowest difficulty keeps the search in these tests short.
    return ProofOfWorkCaptcha(POW_CAPTCHA_SECRET, counters, clock, max_number=1_000, ttl=300)


def pow_challenge(html: str) -> dict[str, Any]:
    """The challenge's public values, read from the form as the browser does."""
    data = re.search(r'data-salt="([^"]*)" data-challenge="([^"]*)" data-max="([^"]*)"', html)
    token = re.search(r'name="shieldon_pow_token" value="([^"]*)"', html)
    return {
        "salt": data.group(1) if data else "",
        "challenge": data.group(2) if data else "",
        "max": int(data.group(3)) if data else 0,
        "token": token.group(1) if token else "",
    }


def pow_solve(html: str) -> str:
    """Do the browser's work: the number whose hash is the challenge."""
    challenge = pow_challenge(html)

    for n in range(challenge["max"] + 1):
        if hashlib.sha256(f"{challenge['salt']}{n}".encode()).hexdigest() == challenge["challenge"]:
            return str(n)

    msg = "The challenge has no solution."
    raise AssertionError(msg)


def pow_input(html: str, answer: str | None = None) -> dict[str, object]:
    return {
        "shieldon_pow": answer if answer is not None else pow_solve(html),
        "shieldon_pow_token": pow_challenge(html)["token"],
    }


def pow_tamper(token: str, part: int, value: str) -> str:
    """The token with one of its five parts replaced."""
    parts = token.split(".")
    parts[part] = value
    return ".".join(parts)


def test_renders_the_challenge_a_status_line_the_fields_the_script_and_a_fallback(
    captcha: ProofOfWorkCaptcha,
) -> None:
    html = captcha.form(VISITOR, FormOptions())
    challenge = pow_challenge(html)

    assert html.startswith('<div class="shieldon-pow-captcha" data-salt="')
    assert (
        'data-max="1000" data-submit="auto" data-working="Checking your browser…"'
        ' data-done="Done. Continuing…"'
    ) in html
    assert 'data-ready="Done. Press the button to continue."' in html
    assert (
        'data-failed="Your browser could not finish the check. Send the form to try a new one."'
        in html
    )
    # Until the script replaces it, the status says a script should run here
    # and what to do when it does not: no <noscript> besides.
    assert (
        '<p class="shieldon-pow-status" role="status" aria-live="polite">This check runs a'
        " script in your browser. If this message stays, JavaScript is off or blocked: turn it"
        " on and reload the page, or, if it is on, the site&apos;s security settings are"
        " blocking the check; please contact the site.</p>"
    ) in html
    assert '<input type="hidden" name="shieldon_pow" value="">' in html
    assert "</div><script>(function (shieldonElement) {" in html
    assert "function challengeForm(container, go)" in html
    assert "function solve(salt, challenge, max)" in html
    assert html.endswith("})(document.currentScript.previousElementSibling);\n</script>")
    assert "<noscript>" not in html
    assert re.fullmatch(r"[a-f0-9]{32}", challenge["salt"])
    assert re.fullmatch(r"[a-f0-9]{64}", challenge["challenge"])
    assert challenge["max"] == 1_000
    assert re.fullmatch(
        challenge["salt"] + r"\.1728000300\.1000\." + challenge["challenge"] + r"\.[\w-]{43}",
        challenge["token"],
    )


def test_waits_for_the_visitor_after_a_failed_try(captcha: ProofOfWorkCaptcha) -> None:
    html = captcha.form(VISITOR, FormOptions(retry=True))

    assert 'data-max="1000" data-submit="manual"' in html


def test_draws_a_new_salt_and_number_for_every_form(captcha: ProofOfWorkCaptcha) -> None:
    first = pow_challenge(captcha.form(VISITOR, FormOptions()))
    second = pow_challenge(captcha.form(VISITOR, FormOptions()))

    assert second["salt"] != first["salt"]
    assert second["challenge"] != first["challenge"]


def test_adds_the_csp_nonce_to_the_script_and_escapes_the_translated_texts(
    captcha: ProofOfWorkCaptcha,
) -> None:
    html = captcha.form(
        VISITOR,
        FormOptions(
            "ja",
            '"n0nce"',
            {
                "pow.blocked": "<script>",
                "pow.working": "<b>確認中</b>",
                "pow.done": "a&b",
                "pow.ready": "it's",
                "pow.failed": '"failed"',
            },
        ),
    )

    assert '<script nonce="&quot;n0nce&quot;">(function (shieldonElement) {' in html
    assert (
        'data-working="&lt;b&gt;確認中&lt;/b&gt;" data-done="a&amp;b" data-ready="it&apos;s"'
        ' data-failed="&quot;failed&quot;"'
    ) in html
    assert 'aria-live="polite">&lt;script&gt;</p>' in html


def test_renders_what_the_browser_script_is_tested_against(captcha: ProofOfWorkCaptcha) -> None:
    # The fixture is a form rendered by the PHP class, with the script left
    # out. Comparing the markup around the random values keeps the two in step.
    def shape(html: str) -> str:
        html = re.sub(r"<script>.*</script>", "<script></script>", html, flags=re.DOTALL)
        html = re.sub(r'"[a-f0-9]{32}"', '"SALT"', html)
        html = re.sub(r'"[a-f0-9]{64}"', '"CHALLENGE"', html)
        return re.sub(r'value="[a-f0-9]{32}\.[^"]+"', 'value="TOKEN"', html)

    fixture = POW_FIXTURE.read_text(encoding="utf-8").strip()

    assert shape(fixture) == shape(captcha.form(VISITOR, FormOptions()))
    # The script's tests find 301 for it, and this driver takes 301.
    assert pow_solve(fixture) == "301"
    assert captcha.verify(VISITOR, pow_input(fixture, "301"))


def test_accepts_the_number_that_hashes_to_the_challenge_once(captcha: ProofOfWorkCaptcha) -> None:
    answer = pow_input(captcha.form(VISITOR, FormOptions()))

    assert captcha.verify(VISITOR, answer)
    assert not captcha.verify(VISITOR, answer)


@pytest.mark.parametrize("n", [0, 1_000])
def test_accepts_a_solution_at_either_end_of_the_range(captcha: ProofOfWorkCaptcha, n: int) -> None:
    # A form whose secret number is known: the challenge is rebuilt and
    # re-signed the way form() does it.
    salt = pow_challenge(captcha.form(VISITOR, FormOptions()))["salt"]
    challenge = hashlib.sha256(f"{salt}{n}".encode()).hexdigest()
    mac = captcha._mac(salt, "1728000300", "1000", challenge, "192.0.2.1")
    token = ".".join((salt, "1728000300", "1000", challenge, mac))

    assert captcha.verify(VISITOR, {"shieldon_pow": str(n), "shieldon_pow_token": token})


def test_spends_the_token_on_a_wrong_number(captcha: ProofOfWorkCaptcha) -> None:
    html = captcha.form(VISITOR, FormOptions())
    wrong = str((int(pow_solve(html)) + 1) % 1_001)

    assert not captcha.verify(VISITOR, pow_input(html, wrong))
    assert not captcha.verify(VISITOR, pow_input(html))


def test_refuses_a_number_above_the_maximum_even_when_it_hashes_right(
    captcha: ProofOfWorkCaptcha,
) -> None:
    # Found by searching past the maximum: a token whose challenge is the
    # hash of 1001 is refused although the hash matches.
    salt = pow_challenge(captcha.form(VISITOR, FormOptions()))["salt"]
    challenge = hashlib.sha256(f"{salt}1001".encode()).hexdigest()
    mac = captcha._mac(salt, "1728000300", "1000", challenge, "192.0.2.1")

    assert not captcha.verify(
        VISITOR,
        {
            "shieldon_pow": "1001",
            "shieldon_pow_token": ".".join((salt, "1728000300", "1000", challenge, mac)),
        },
    )


def test_refuses_a_token_issued_to_another_ip_address_without_spending_it(
    captcha: ProofOfWorkCaptcha,
) -> None:
    answer = pow_input(captcha.form(VISITOR, FormOptions()))

    assert not captcha.verify(Visitor("192.0.2.2"), answer)
    assert captcha.verify(VISITOR, answer)


def test_refuses_an_expired_token(captcha: ProofOfWorkCaptcha, clock: FrozenClock) -> None:
    answer = pow_input(captcha.form(VISITOR, FormOptions()))
    clock.advance(300)

    assert not captcha.verify(VISITOR, answer)


def test_accepts_a_token_until_its_last_second(
    captcha: ProofOfWorkCaptcha, clock: FrozenClock
) -> None:
    answer = pow_input(captcha.form(VISITOR, FormOptions()))
    clock.advance(299)

    assert captcha.verify(VISITOR, answer)


@pytest.mark.parametrize(
    ("ahead", "passes"),
    [
        pytest.param(0, True, id="in step"),
        pytest.param(ProofOfWorkCaptcha.CLOCK_SKEW, True, id="the most skew allowed"),
        pytest.param(ProofOfWorkCaptcha.CLOCK_SKEW + 1, False, id="one second more"),
    ],
)
def test_allows_a_few_seconds_of_clock_skew_between_servers_no_more(
    captcha: ProofOfWorkCaptcha, counters: InMemoryCounterStore, ahead: int, passes: bool
) -> None:
    # Issued by a server whose clock runs ahead of this one.
    other = ProofOfWorkCaptcha(
        POW_CAPTCHA_SECRET, counters, FrozenClock(1_728_000_000 + ahead), max_number=1_000, ttl=300
    )

    assert captcha.verify(VISITOR, pow_input(other.form(VISITOR, FormOptions()))) is passes


def test_refuses_a_token_that_expires_later_than_the_lifetime_allows(
    captcha: ProofOfWorkCaptcha, counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    # A secret shared with a driver configured with a longer lifetime signs
    # tokens this one must not honour.
    longer = ProofOfWorkCaptcha(POW_CAPTCHA_SECRET, counters, clock, max_number=1_000, ttl=3_600)
    answer = pow_input(longer.form(VISITOR, FormOptions()))

    assert not captcha.verify(VISITOR, answer)
    assert longer.verify(VISITOR, answer)


@pytest.mark.parametrize(
    ("part", "value"),
    [
        pytest.param(0, lambda _: "a" * 32, id="another salt"),
        pytest.param(1, lambda expires: str(int(expires) + 60), id="a later expiry"),
        pytest.param(2, lambda _: "999", id="another maximum"),
        pytest.param(
            3, lambda _: hashlib.sha256(b"a known input").hexdigest(), id="an easier challenge"
        ),
        pytest.param(4, lambda _: "A" * 43, id="another MAC"),
    ],
)
def test_refuses_a_token_signed_with_another_secret_or_tampered_with_without_spending_it(
    captcha: ProofOfWorkCaptcha,
    counters: InMemoryCounterStore,
    part: int,
    value: Callable[[str], str],
) -> None:
    html = captcha.form(VISITOR, FormOptions())
    answer = pow_input(html)
    token = str(answer["shieldon_pow_token"])
    tampered = pow_tamper(token, part, value(token.split(".")[part]))

    assert tampered != token
    assert not captcha.verify(VISITOR, {**answer, "shieldon_pow_token": tampered})
    assert counters.get(f"shieldon:captcha:pow:{pow_challenge(html)['salt']}") == 0
    assert captcha.verify(VISITOR, answer)


def test_refuses_a_token_from_a_driver_with_another_secret(
    captcha: ProofOfWorkCaptcha, counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    other = ProofOfWorkCaptcha("x" * 32, counters, clock, max_number=1_000)
    html = other.form(VISITOR, FormOptions())

    assert not captcha.verify(VISITOR, pow_input(html))
    assert counters.get(f"shieldon:captcha:pow:{pow_challenge(html)['salt']}") == 0


def _upper_challenge(answer: dict[str, object]) -> dict[str, object]:
    token = str(answer["shieldon_pow_token"])
    return {**answer, "shieldon_pow_token": pow_tamper(token, 3, token.split(".")[3].upper())}


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(lambda _: {}, id="nothing"),
        pytest.param(lambda a: {"shieldon_pow": a["shieldon_pow"]}, id="no token"),
        pytest.param(lambda a: {"shieldon_pow_token": a["shieldon_pow_token"]}, id="no answer"),
        pytest.param(lambda a: {**a, "shieldon_pow": [a["shieldon_pow"]]}, id="array answer"),
        pytest.param(
            lambda a: {**a, "shieldon_pow_token": [a["shieldon_pow_token"]]}, id="array token"
        ),
        pytest.param(lambda a: {**a, "shieldon_pow": ""}, id="empty answer"),
        pytest.param(lambda a: {**a, "shieldon_pow": "-1"}, id="negative answer"),
        pytest.param(lambda a: {**a, "shieldon_pow": "0" + a["shieldon_pow"]}, id="leading zero"),
        pytest.param(lambda a: {**a, "shieldon_pow": " " + a["shieldon_pow"]}, id="spaces"),
        pytest.param(
            lambda a: {**a, "shieldon_pow": a["shieldon_pow"] + "\n"}, id="trailing newline"
        ),
        pytest.param(lambda a: {**a, "shieldon_pow": a["shieldon_pow"] + ".0"}, id="decimal"),
        pytest.param(lambda a: {**a, "shieldon_pow": "9" * 100_000}, id="oversized answer"),
        pytest.param(lambda a: {**a, "shieldon_pow": "٣"}, id="a digit outside ASCII"),
        pytest.param(lambda a: {**a, "shieldon_pow_token": "not a token"}, id="malformed token"),
        pytest.param(
            lambda a: {**a, "shieldon_pow_token": a["shieldon_pow_token"] + "\n"},
            id="token with a newline",
        ),
        pytest.param(
            lambda a: {**a, "shieldon_pow_token": a["shieldon_pow_token"] + "a" * 100_000},
            id="oversized token",
        ),
        pytest.param(_upper_challenge, id="upper-case challenge"),
    ],
)
def test_refuses_missing_malformed_or_oversized_fields_without_spending_the_token(
    captcha: ProofOfWorkCaptcha, change: Callable[[dict[str, Any]], dict[str, object]]
) -> None:
    html = captcha.form(VISITOR, FormOptions())

    assert not captcha.verify(VISITOR, change(pow_input(html)))
    assert captcha.verify(VISITOR, pow_input(html))


def test_uses_the_default_difficulty_when_none_is_given(
    counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    captcha = ProofOfWorkCaptcha(POW_CAPTCHA_SECRET, counters, clock)

    assert pow_challenge(captcha.form(VISITOR, FormOptions()))["max"] == 250_000
    assert ProofOfWorkCaptcha.DEFAULT_MAX_NUMBER == 250_000


@pytest.mark.parametrize(
    "top", [ProofOfWorkCaptcha.MIN_MAX_NUMBER, ProofOfWorkCaptcha.MAX_MAX_NUMBER]
)
def test_accepts_the_extreme_difficulties(
    counters: InMemoryCounterStore, clock: FrozenClock, top: int
) -> None:
    captcha = ProofOfWorkCaptcha(POW_CAPTCHA_SECRET, counters, clock, max_number=top)

    assert pow_challenge(captcha.form(VISITOR, FormOptions()))["max"] == top


@pytest.mark.parametrize(
    ("options", "message"),
    [
        pytest.param(
            {"secret": "s" * 15},
            "The proof-of-work CAPTCHA secret must be at least 16 bytes long.",
            id="short secret",
        ),
        pytest.param(
            {"max_number": 999},
            "The proof-of-work CAPTCHA difficulty must be between 1000 and 10000000, 999 given.",
            id="too easy",
        ),
        pytest.param(
            {"max_number": 10_000_001},
            "The proof-of-work CAPTCHA difficulty must be between 1000 and 10000000,"
            " 10000001 given.",
            id="too hard",
        ),
        pytest.param(
            {"ttl": 0},
            "The proof-of-work CAPTCHA lifetime must be at least one second, 0 given.",
            id="no lifetime",
        ),
    ],
)
def test_rejects_unsafe_options(
    counters: InMemoryCounterStore, clock: FrozenClock, options: dict[str, Any], message: str
) -> None:
    arguments: dict[str, Any] = {
        "secret": POW_CAPTCHA_SECRET,
        "counters": counters,
        "clock": clock,
        **options,
    }

    with pytest.raises(ValueError, match="^" + re.escape(message) + "$"):
        ProofOfWorkCaptcha(**arguments)


def test_keeps_the_secret_out_of_its_representation(captcha: ProofOfWorkCaptcha) -> None:
    assert POW_CAPTCHA_SECRET not in repr(captcha)
