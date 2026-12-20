"""ReCaptchaTest.php: reCAPTCHA v2 and v3, Turnstile and the form options."""

import re
from collections.abc import Callable

import pytest
from tests.fakes.fake_form_poster import FakeFormPoster

from shieldon.captcha.form_options import FormOptions
from shieldon.captcha.re_captcha import ReCaptcha
from shieldon.captcha.re_captcha_v3 import ReCaptchaV3
from shieldon.captcha.site_verification import SiteVerification
from shieldon.captcha.turnstile import Turnstile
from shieldon.inspection.visitor import Visitor

VISITOR = Visitor("2001:DB8::1")


@pytest.fixture
def poster() -> FakeFormPoster:
    return FakeFormPoster()


def test_renders_the_recaptcha_v2_widget_in_the_visitor_language(poster: FakeFormPoster) -> None:
    html = ReCaptcha(poster, 'site"key', "secret").form(VISITOR, FormOptions("zh_TW", "n0nce"))

    assert '<div class="g-recaptcha" data-sitekey="site&quot;key"></div>' in html
    assert (
        'src="https://www.google.com/recaptcha/api.js?hl=zh-TW" async defer nonce="n0nce"' in html
    )
    assert "<noscript>" in html


def test_renders_the_recaptcha_v3_token_script_with_safe_literals(poster: FakeFormPoster) -> None:
    html = ReCaptchaV3(poster, "</script>", "secret", action="login/check").form(
        VISITOR, FormOptions("ja")
    )

    assert 'name="g-recaptcha-response"' in html
    assert 'api.js?render=%3C%2Fscript%3E&amp;hl=ja"' in html
    assert 'grecaptcha.execute("\\u003C\\/script\\u003E", { action: "login\\/check" })' in html
    assert "typeof grecaptcha === 'undefined'" in html
    assert "nonce=" not in html


def test_puts_the_nonce_on_both_recaptcha_v3_scripts(poster: FakeFormPoster) -> None:
    html = ReCaptchaV3(poster, "key", "secret").form(VISITOR, FormOptions("en", "abc"))

    assert html.count(' nonce="abc"') == 2


def test_waits_for_the_visitor_on_every_page_so_a_failed_try_cannot_loop(
    poster: FakeFormPoster,
) -> None:
    # The reCAPTCHA v3 script only asks Google for a token when the visitor
    # sends the form; it never sends the form by itself, so the page after a
    # failed try (retry) needs nothing different.
    captcha = ReCaptchaV3(poster, "key", "secret")
    html = captcha.form(VISITOR, FormOptions("en"))

    assert captcha.form(VISITOR, FormOptions("en", retry=True)) == html
    assert html.count("form.submit()") == 1
    assert html.index("form.addEventListener('submit'") < html.index("form.submit()")


def test_renders_the_turnstile_widget(poster: FakeFormPoster) -> None:
    html = Turnstile(poster, "key", "secret").form(VISITOR, FormOptions("zh-TW", "abc"))

    assert '<div class="cf-turnstile" data-sitekey="key" data-language="zh-tw"></div>' in html
    assert (
        'src="https://challenges.cloudflare.com/turnstile/v0/api.js" async defer nonce="abc"'
        in html
    )


def test_falls_back_to_english_for_a_malformed_locale() -> None:
    assert FormOptions('"><script>').locale == "en"
    assert FormOptions("zh_Hant_TW").locale == "zh-Hant-TW"


def test_keeps_the_form_options_it_is_given() -> None:
    text = {"noscript": "x"}
    options = FormOptions("ja", "n", text, retry=True)
    text["noscript"] = "changed"

    assert (options.locale, options.nonce, options.retry) == ("ja", "n", True)
    assert options.text("noscript", "default") == "x"
    assert options.text("missing", "default") == "default"
    assert FormOptions().nonce is None
    assert not FormOptions().retry


@pytest.mark.parametrize(
    ("kind", "field", "url"),
    [
        pytest.param(
            ReCaptcha,
            "g-recaptcha-response",
            "https://www.google.com/recaptcha/api/siteverify",
            id="reCAPTCHA v2",
        ),
        pytest.param(
            Turnstile,
            "cf-turnstile-response",
            "https://challenges.cloudflare.com/turnstile/v0/siteverify",
            id="Turnstile",
        ),
    ],
)
def test_verifies_the_token_with_the_provider(
    poster: FakeFormPoster, kind: type[ReCaptcha | Turnstile], field: str, url: str
) -> None:
    captcha = kind(poster, "key", "secret")

    assert captcha.verify(VISITOR, {field: "token"})
    assert poster.posts == [
        (url, {"secret": "secret", "response": "token", "remoteip": "2001:db8::1"})
    ]


@pytest.mark.parametrize(
    "reply",
    [
        pytest.param({"success": False, "error-codes": ["invalid-input-response"]}, id="refused"),
        pytest.param({"success": "true"}, id="truthy but not true"),
        pytest.param({"success": 1}, id="one, not true"),
        pytest.param(None, id="unreachable"),
    ],
)
def test_fails_when_the_provider_refuses_the_token_or_cannot_be_reached(
    reply: dict[str, object] | None,
) -> None:
    poster = FakeFormPoster(reply, unreachable=reply is None)

    assert not ReCaptcha(poster, "key", "secret").verify(VISITOR, {"g-recaptcha-response": "token"})
    assert not Turnstile(poster, "key", "secret").verify(
        VISITOR, {"cf-turnstile-response": "token"}
    )


@pytest.mark.parametrize(
    "token",
    [
        pytest.param("", id="empty"),
        pytest.param(["token"], id="array"),
        pytest.param("a" * 4097, id="oversized"),
        pytest.param("é" * 2049, id="oversized in bytes"),
        pytest.param(None, id="missing"),
    ],
)
def test_fails_without_asking_the_provider_when_the_token_is_missing_or_oversized(
    poster: FakeFormPoster, token: object
) -> None:
    captcha = ReCaptcha(poster, "key", "secret")

    assert not captcha.verify(VISITOR, {"g-recaptcha-response": token})
    assert poster.posts == []


def test_sends_a_token_of_the_largest_size(poster: FakeFormPoster) -> None:
    assert ReCaptcha(poster, "key", "secret").verify(VISITOR, {"g-recaptcha-response": "a" * 4096})


@pytest.mark.parametrize(
    ("reply", "passes"),
    [
        pytest.param(
            {"success": True, "score": 0.9, "action": "shieldon_challenge"}, True, id="person"
        ),
        pytest.param(
            {"success": True, "score": 0.5, "action": "shieldon_challenge"},
            True,
            id="at the threshold",
        ),
        pytest.param(
            {"success": True, "score": 1, "action": "shieldon_challenge"}, True, id="whole score"
        ),
        pytest.param(
            {"success": True, "score": 0.1, "action": "shieldon_challenge"}, False, id="bot"
        ),
        pytest.param({"success": True, "score": 0.9, "action": "login"}, False, id="other action"),
        pytest.param({"success": True, "action": "shieldon_challenge"}, False, id="no score"),
        pytest.param(
            {"success": True, "score": "0.9", "action": "shieldon_challenge"},
            False,
            id="text score",
        ),
        pytest.param(
            {"success": True, "score": True, "action": "shieldon_challenge"},
            False,
            id="boolean score",
        ),
        pytest.param(
            {"success": False, "score": 0.9, "action": "shieldon_challenge"}, False, id="refused"
        ),
    ],
)
def test_passes_a_recaptcha_v3_token_only_with_the_action_and_a_high_enough_score(
    reply: dict[str, object], passes: bool
) -> None:
    captcha = ReCaptchaV3(FakeFormPoster(reply), "key", "secret", min_score=0.5)

    assert captcha.verify(VISITOR, {"g-recaptcha-response": "token"}) is passes


def test_fails_a_recaptcha_v3_token_google_cannot_check() -> None:
    captcha = ReCaptchaV3(FakeFormPoster(unreachable=True), "key", "secret")

    assert not captcha.verify(VISITOR, {"g-recaptcha-response": "token"})


@pytest.mark.parametrize(
    ("make", "message"),
    [
        pytest.param(
            lambda poster: ReCaptcha(poster, " ", "secret"),
            "The CAPTCHA site key must not be empty.",
            id="v2 site key",
        ),
        pytest.param(
            lambda poster: ReCaptcha(poster, "key", ""),
            "The CAPTCHA secret key must not be empty.",
            id="v2 secret",
        ),
        pytest.param(
            lambda poster: Turnstile(poster, "", "secret"),
            "The CAPTCHA site key must not be empty.",
            id="Turnstile site key",
        ),
        pytest.param(
            lambda poster: Turnstile(poster, "key", " "),
            "The CAPTCHA secret key must not be empty.",
            id="Turnstile secret",
        ),
        pytest.param(
            lambda poster: ReCaptchaV3(poster, "key", "secret", min_score=1.5),
            "The reCAPTCHA v3 score must be between 0 and 1, 1.5 given.",
            id="v3 score",
        ),
        pytest.param(
            lambda poster: ReCaptchaV3(poster, "key", "secret", min_score=-2),
            "The reCAPTCHA v3 score must be between 0 and 1, -2 given.",
            id="v3 whole score",
        ),
        pytest.param(
            lambda poster: ReCaptchaV3(poster, "key", "secret", min_score=-0.00001),
            "The reCAPTCHA v3 score must be between 0 and 1, -1.0E-5 given.",
            id="v3 score in PHP's exponent form",
        ),
        pytest.param(
            lambda poster: ReCaptchaV3(poster, "key", "secret", min_score=1.25e20),
            "The reCAPTCHA v3 score must be between 0 and 1, 1.25E+20 given.",
            id="v3 score with a large exponent",
        ),
        pytest.param(
            lambda poster: ReCaptchaV3(poster, "key", "secret", min_score=float("inf")),
            "The reCAPTCHA v3 score must be between 0 and 1, INF given.",
            id="v3 score infinite",
        ),
        pytest.param(
            # PHP's range check lets NaN through (and no token then passes);
            # the port refuses it.
            lambda poster: ReCaptchaV3(poster, "key", "secret", min_score=float("nan")),
            "The reCAPTCHA v3 score must be between 0 and 1, NAN given.",
            id="v3 score NaN, refused unlike PHP",
        ),
        pytest.param(
            lambda poster: ReCaptchaV3(poster, "key", "secret", action="a-b"),
            'The reCAPTCHA v3 action may only contain letters, digits, "_" and "/".',
            id="v3 action",
        ),
    ],
)
def test_rejects_empty_keys_and_bad_recaptcha_v3_options(
    poster: FakeFormPoster, make: Callable[[FakeFormPoster], object], message: str
) -> None:
    with pytest.raises(ValueError, match="^" + re.escape(message) + "$"):
        make(poster)


def test_keeps_the_secret_key_out_of_its_representation(poster: FakeFormPoster) -> None:
    drivers = [
        ReCaptcha(poster, "site", "hidden-secret"),
        ReCaptchaV3(poster, "site", "hidden-secret"),
        Turnstile(poster, "site", "hidden-secret"),
        SiteVerification(poster, "https://example.com", "hidden-secret", "field"),
    ]

    for driver in drivers:
        assert "hidden-secret" not in repr(driver)
