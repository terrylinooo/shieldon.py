"""Guard: what the middleware answers for each verdict."""

from collections.abc import Mapping

import pytest
from tests.fakes.fake_captcha import FakeCaptcha
from tests.fakes.protected_site import ProtectedSite

from shieldon.actions.resolve_challenge import ResolveChallenge
from shieldon.captcha.form_options import FormOptions
from shieldon.captcha.has_styles import HasStyles
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.firewall import Firewall
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.middleware.guard import Guard
from shieldon.middleware.pages import DefaultPages
from shieldon.rules.rule import Rule

VISITOR = Visitor("192.0.2.10")
CHALLENGE = Verdict.challenge(Reason.MINUTELY_LIMIT)


class StyledCaptcha(HasStyles):
    """A CAPTCHA with a stylesheet, that passes the answer "human"."""

    def styles(self) -> str:
        return ".puzzle{width:320px}"

    def form(self, visitor: Visitor, options: FormOptions) -> str:
        return f'<input name="answer" lang="{options.locale}">'

    def verify(self, visitor: Visitor, input: Mapping[str, object]) -> bool:
        return input.get("answer") == "human"


def plain_guard(**options: object) -> Guard:
    return Guard(Firewall(InspectionPipeline()), **options)  # type: ignore[arg-type]


def test_answers_a_queued_visitor_with_503_and_when_to_come_back() -> None:
    answer = plain_guard().respond(
        VISITOR, Verdict.queue(context={"retry_after": 30, "position": 4}), "/"
    )

    assert answer.status == 503
    assert dict(answer.headers)["Retry-After"] == "30"
    assert b"Please wait" in answer.body
    assert b"try again in 30 seconds" in answer.body


def test_reads_a_retry_after_or_position_that_is_a_bool_as_none() -> None:
    answer = plain_guard().respond(
        VISITOR, Verdict.queue(context={"retry_after": True, "position": True}), "/"
    )

    assert "Retry-After" not in dict(answer.headers)
    assert b"seconds" not in answer.body
    assert b"number" not in answer.body


def test_blocks_a_challenged_visitor_when_there_is_no_captcha() -> None:
    guard = plain_guard()

    assert not guard.is_challenge_form("POST", Guard.CHALLENGE_PATH)

    answer = guard.respond(VISITOR, CHALLENGE, "/")

    assert answer.status == 403
    assert b"Access denied" in answer.body

    with pytest.raises(ValueError, match="no challenge form without a CAPTCHA"):
        guard.answer(VISITOR, {"answer": "human"})


def test_sends_a_visitor_banned_for_good_back_without_checking_the_answer() -> None:
    # ChallengeController: a Denied outcome redirects back, where the firewall
    # shows the rejection page; the CAPTCHA is never checked.
    site = ProtectedSite()
    site.rules.save(Rule.deny(VISITOR.ip, Reason.MANUAL_BAN, site.clock.now()))

    answer = site.guard.answer(VISITOR, {"return": "/shop", "answer": "human"})

    assert answer.status == 303
    assert dict(answer.headers)["Location"] == "/shop"
    assert site.captcha.verified == 0


def test_has_no_answer_for_an_allowed_visitor() -> None:
    with pytest.raises(ValueError, match="no answer to send"):
        plain_guard().respond(VISITOR, Verdict.allow(), "/")


def test_needs_a_resolve_challenge_with_a_captcha() -> None:
    with pytest.raises(ValueError, match="needs a ResolveChallenge"):
        plain_guard(captcha=FakeCaptcha())


@pytest.mark.parametrize(
    "path", ["", "/", "shieldon", "//x", "/a b", "/a?b", "/café", "/a\\b", "/" + "a" * 2048]
)
def test_refuses_a_challenge_path_that_is_not_a_plain_path(path: str) -> None:
    with pytest.raises(ValueError, match="challenge path"):
        plain_guard(challenge_path=path)


def test_knows_the_challenge_form_by_its_method_and_path() -> None:
    guard = ProtectedSite().guard

    assert guard.is_challenge_form("POST", "/shieldon/challenge")
    assert guard.is_challenge_form("post", "/shieldon/challenge")
    assert not guard.is_challenge_form("GET", "/shieldon/challenge")
    assert not guard.is_challenge_form("POST", "/shieldon/challenge/")
    assert not guard.is_challenge_form("POST", "/shop")


def test_takes_a_challenge_path_of_your_own() -> None:
    site = ProtectedSite()
    guard = Guard(
        site.firewall,
        captcha=site.captcha,
        resolve=ResolveChallenge(site.rules, site.pipeline),
        challenge_path="/verify",
    )

    page = guard.respond(VISITOR, CHALLENGE, "/app/shop", base="/app/")

    assert guard.is_challenge_form("POST", "/verify")
    assert b'<form method="post" action="/app/verify">' in page.body


def test_puts_the_form_action_and_the_page_to_return_to_in_the_challenge() -> None:
    answer = ProtectedSite().guard.respond(VISITOR, CHALLENGE, "/shop?a=1&b=%22")

    assert answer.status == 403
    assert (
        b'<form method="post" action="/shieldon/challenge">'
        b'<input type="hidden" name="return" value="/shop?a=1&amp;b=%22">'
    ) in answer.body


def test_answers_a_wrong_answer_with_422_and_a_new_challenge() -> None:
    site = ProtectedSite()

    again = site.guard.answer(VISITOR, {"return": "/shop", "answer": "robot"}, base="/app")

    assert again.status == 422
    assert "Retry-After" not in dict(again.headers)
    assert b"That was not right" in again.body
    assert b'action="/app/shieldon/challenge"' in again.body
    assert b'name="return" value="/shop"' in again.body
    assert site.captcha.verified == 1


def test_puts_the_captcha_styles_and_options_in_the_page() -> None:
    site = ProtectedSite()
    captcha = StyledCaptcha()
    retries: list[bool] = []

    def options(visitor: Visitor, retry: bool) -> FormOptions:
        retries.append(retry)
        return FormOptions("zh_TW", nonce="n0nce", retry=retry)

    guard = Guard(
        site.firewall,
        captcha=captcha,
        resolve=ResolveChallenge(site.rules, site.pipeline),
        form_options=options,
    )

    page = guard.respond(VISITOR, CHALLENGE, "/").body
    again = guard.answer(VISITOR, {"answer": "robot"}).body

    assert b'<style nonce="n0nce">.puzzle{width:320px}</style>' in page
    assert b'lang="zh-TW"' in page
    assert b"That was not right" in again
    assert retries == [False, True]


def test_never_lets_a_stylesheet_end_its_style_element() -> None:
    class EvilCaptcha(HasStyles):
        def styles(self) -> str:
            return "a{}</STYLE><script>alert(1)</script>"

        def form(self, visitor: Visitor, options: FormOptions) -> str:
            return ""

        def verify(self, visitor: Visitor, input: Mapping[str, object]) -> bool:
            return False

    site = ProtectedSite()
    guard = Guard(
        site.firewall, captcha=EvilCaptcha(), resolve=ResolveChallenge(site.rules, site.pipeline)
    )

    page = guard.respond(VISITOR, CHALLENGE, "/").body

    assert b"<style>a{}<\\/style><script>alert(1)</script></style>" in page
    assert page.lower().count(b"</style") == 1


def test_draws_the_pages_of_the_application() -> None:
    class Pages:
        def blocked(self, verdict: Verdict) -> str:
            return f"blocked: {verdict.action}"

        def challenge(self, form: str, styles: str | None, options: FormOptions) -> str:
            return f"challenge: {styles} {options.retry}"

    site = ProtectedSite()
    guard = Guard(
        site.firewall,
        captcha=site.captcha,
        resolve=ResolveChallenge(site.rules, site.pipeline),
        pages=Pages(),
    )

    assert guard.respond(VISITOR, Verdict.deny(Reason.IP_DENIED), "/").body == b"blocked: deny"
    assert guard.respond(VISITOR, CHALLENGE, "/").body == b"challenge: None False"


@pytest.mark.parametrize(
    ("body", "content_type", "fields"),
    [
        (b"a=1&a=2&b=", "application/x-www-form-urlencoded", {"a": "2", "b": ""}),
        (b"a=%E4%BD%A0", "Application/X-WWW-Form-Urlencoded; charset=UTF-8", {"a": "你"}),
        (b"a=1", "text/plain", {}),
        (b"a=1&" * 101, "application/x-www-form-urlencoded", {}),
        (b"a" * (Guard.MAX_FORM_BYTES + 1), "application/x-www-form-urlencoded", {}),
    ],
)
def test_parses_only_a_small_urlencoded_form(
    body: bytes, content_type: str, fields: dict[str, str]
) -> None:
    assert Guard.parse_form(body, content_type) == fields


@pytest.mark.parametrize(
    ("target", "location"),
    [
        ("/a?b=c", "/a?b=c"),
        ("/café", "/caf%C3%A9"),
        ('/a"<b>', "/a%22%3Cb%3E"),
        ("/a b\r\nSet-Cookie: x", "/"),
        ("/a\\b", "/"),
        ("/\\evil.example", "/"),
        ("//evil.example", "/"),
        ("https://evil.example/", "/"),
        ("", "/"),
        ("/" + "a" * 2047, "/" + "a" * 2047),
        ("/" + "a" * 2048, "/"),
    ],
)
def test_keeps_the_redirect_on_the_site(target: str, location: str) -> None:
    # Laravel's ReturnPath, then the characters a header cannot carry encoded.
    site = ProtectedSite()

    answer = site.guard.answer(VISITOR, {"return": target, "answer": "human"})

    assert answer.status == 303
    assert dict(answer.headers)["Location"] == location


def test_returns_to_the_root_without_a_page_to_return_to() -> None:
    answer = ProtectedSite().guard.answer(VISITOR, {"answer": "human"})

    assert dict(answer.headers)["Location"] == "/"


def test_gives_the_guard_a_source_holds() -> None:
    guard = plain_guard()

    assert Guard.of(guard) is guard
    assert Guard.of(lambda: guard) is guard


def test_shows_the_queue_position_and_the_reason_only_when_asked() -> None:
    queued = Verdict.queue(context={"position": 4})
    denied = Verdict.deny(Reason.IP_DENIED)

    assert b"number 4 in the queue" in plain_guard().respond(VISITOR, queued, "/").body
    assert b"ip_denied" not in plain_guard().respond(VISITOR, denied, "/").body

    shown = plain_guard(pages=DefaultPages(show_reason=True))

    assert b"Reason: <code>ip_denied</code>" in shown.respond(VISITOR, denied, "/").body
    assert b"Reason" not in shown.respond(VISITOR, Verdict(Action.DENY), "/").body


def test_leaves_the_action_of_a_page_to_the_verdict() -> None:
    answer = plain_guard().respond(VISITOR, Verdict(Action.DENY), "/")

    assert answer.status == 403
    assert "Retry-After" not in dict(answer.headers)
