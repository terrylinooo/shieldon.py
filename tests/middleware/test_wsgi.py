"""The WSGI middleware end to end: allowed, banned, and the CAPTCHA solved."""

import io
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from urllib.parse import urlencode
from wsgiref.types import StartResponse, WSGIEnvironment
from wsgiref.util import setup_testing_defaults

import pytest
from tests.fakes.protected_site import ProtectedSite

from shieldon.events.visitor_blocked import VisitorBlocked
from shieldon.http.visitor_factory import VisitorFactory
from shieldon.middleware.guard import Guard
from shieldon.middleware.wsgi import WsgiMiddleware
from shieldon.rules.escalation import Escalation


def app(environ: WSGIEnvironment, start_response: StartResponse) -> Iterable[bytes]:
    start_response("200 OK", [("Content-Type", "text/plain")])
    return [b"hello"]


@dataclass
class Answer:
    status: str = ""
    headers: dict[str, str] = field(default_factory=dict)
    body: bytes = b""
    chunks: list[bytes] = field(default_factory=list)


def call(
    middleware: WsgiMiddleware,
    ip: str = "192.0.2.10",
    method: str = "GET",
    path: str = "/shop",
    query: str = "",
    form: dict[str, str] | None = None,
    **extra: object,
) -> Answer:
    environ: WSGIEnvironment = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": query,
        "REMOTE_ADDR": ip,
    }
    setup_testing_defaults(environ)

    if form is not None:
        body = urlencode(form).encode()
        environ["CONTENT_TYPE"] = "application/x-www-form-urlencoded"
        environ["CONTENT_LENGTH"] = str(len(body))
        environ["wsgi.input"] = io.BytesIO(body)

    environ.update(extra)
    answer = Answer()

    def start_response(
        status: str, headers: list[tuple[str, str]], exc_info: object = None, /
    ) -> Callable[[bytes], object]:
        answer.status = status
        answer.headers = dict(headers)
        return answer.chunks.append

    answer.body = b"".join(middleware(environ, start_response))

    return answer


@pytest.fixture
def site() -> ProtectedSite:
    return ProtectedSite()


@pytest.fixture
def middleware(site: ProtectedSite) -> WsgiMiddleware:
    return WsgiMiddleware(app, site.guard)


def test_lets_an_allowed_request_through_untouched(middleware: WsgiMiddleware) -> None:
    answer = call(middleware)

    assert answer.status == "200 OK"
    assert answer.body == b"hello"


def test_answers_a_banned_address_with_the_block_page(
    site: ProtectedSite, middleware: WsgiMiddleware
) -> None:
    site.ban("192.0.2.10")

    answer = call(middleware)

    assert answer.status == "403 Forbidden"
    assert b"Access denied" in answer.body
    assert b"hello" not in answer.body
    assert answer.headers["Content-Type"] == "text/html; charset=utf-8"
    assert answer.headers["Cache-Control"] == "no-store"
    assert answer.headers["Content-Length"] == str(len(answer.body))
    assert "Retry-After" not in answer.headers
    assert call(middleware, ip="192.0.2.11").status == "200 OK"


def answer_challenge(middleware: WsgiMiddleware, form: dict[str, str], **extra: str) -> Answer:
    return call(middleware, method="POST", path=Guard.CHALLENGE_PATH, form=form, **extra)


def test_challenges_a_visitor_over_the_limit_until_they_solve_the_captcha(
    site: ProtectedSite, middleware: WsgiMiddleware
) -> None:
    for _ in range(3):
        assert call(middleware).status == "200 OK"

    page = call(middleware, query="page=2")

    assert page.status == "403 Forbidden"
    assert page.headers["Retry-After"] == "3600"
    assert (
        b'<form method="post" action="/shieldon/challenge">'
        b'<input type="hidden" name="return" value="/shop?page=2">'
    ) in page.body
    assert b'<input name="answer"' in page.body

    wrong = answer_challenge(middleware, {"return": "/shop?page=2"})

    assert wrong.status.startswith("422 ")  # "Unprocessable Entity" before Python 3.13
    assert b"That was not right" in wrong.body
    assert site.captcha.verified == 1

    solved = answer_challenge(middleware, {"return": "/shop?page=2", "answer": "human"})

    assert solved.status == "303 See Other"
    assert solved.headers["Location"] == "/shop?page=2"
    assert solved.body == b""
    assert call(middleware, query="page=2").body == b"hello"


def test_never_counts_an_answer_as_one_more_request() -> None:
    # FirewallMiddleware::isChallengeForm(): the form is not inspected, so the
    # answers neither feed the escalation nor log blocked visits.
    escalating = ProtectedSite(escalation=Escalation(attempts=3))
    middleware = WsgiMiddleware(app, escalating.guard)

    for _ in range(4):
        call(middleware)

    for _ in range(5):
        assert answer_challenge(middleware, {"answer": "robot"}).status.startswith("422")

    solved = answer_challenge(middleware, {"return": "/shop", "answer": "human"})

    assert solved.status == "303 See Other"
    assert call(middleware).body == b"hello"
    blocked = [e for e in escalating.events.events if isinstance(e, VisitorBlocked)]
    assert len(blocked) == 1  # the request that tripped the filter


def test_answers_the_challenge_form_below_the_mount_point(
    site: ProtectedSite, middleware: WsgiMiddleware
) -> None:
    for _ in range(4):
        call(middleware, SCRIPT_NAME="/app")

    page = call(middleware, SCRIPT_NAME="/app")

    assert b'action="/app/shieldon/challenge"' in page.body
    assert b'name="return" value="/app/shop"' in page.body

    solved = answer_challenge(
        middleware, {"return": "/app/shop", "answer": "human"}, SCRIPT_NAME="/app"
    )

    assert solved.headers["Location"] == "/app/shop"


def test_inspects_the_challenge_path_as_any_other_without_a_captcha(site: ProtectedSite) -> None:
    middleware = WsgiMiddleware(app, Guard(site.firewall))
    site.ban("192.0.2.10")

    answer = answer_challenge(middleware, {"answer": "human"})

    assert answer.status == "403 Forbidden"
    assert b"Access denied" in answer.body


@pytest.mark.parametrize(
    "extra",
    [
        pytest.param({"CONTENT_LENGTH": str(Guard.MAX_FORM_BYTES + 1)}, id="too large"),
        pytest.param({"CONTENT_LENGTH": "a lot"}, id="not a number"),
        pytest.param({"CONTENT_LENGTH": ""}, id="empty"),
        pytest.param({"CONTENT_TYPE": "multipart/form-data; boundary=x"}, id="not urlencoded"),
    ],
)
def test_reads_no_form_it_cannot_take(
    site: ProtectedSite, middleware: WsgiMiddleware, extra: dict[str, str]
) -> None:
    for _ in range(4):
        call(middleware)

    answer = answer_challenge(middleware, {"answer": "human"}, **extra)

    assert answer.status.startswith("422")
    assert site.captcha.verified == 1


def test_never_lets_the_page_to_return_to_leave_the_site(
    site: ProtectedSite, middleware: WsgiMiddleware
) -> None:
    for _ in range(4):
        call(middleware, path="//evil.example/x")

    page = call(middleware, path="//evil.example/x")
    solved = answer_challenge(middleware, {"return": "//evil.example/x", "answer": "human"})

    assert b'name="return" value="/"' in page.body
    assert solved.headers["Location"] == "/"


def test_encodes_the_page_to_return_to(site: ProtectedSite, middleware: WsgiMiddleware) -> None:
    path = "/caf\xc3\xa9 menu"  # PEP 3333: PATH_INFO holds the bytes as latin-1
    query = "q=caf\xc3\xa9&r=%C3%A9"  # QUERY_STRING too, raw or escaped as sent

    for _ in range(4):
        call(middleware, path=path, query=query)

    page = call(middleware, path=path, query=query)

    assert b'value="/caf%C3%A9%20menu?q=caf%C3%A9&amp;r=%C3%A9"' in page.body


def test_encodes_a_path_that_is_not_a_native_string_as_utf8(
    site: ProtectedSite, middleware: WsgiMiddleware
) -> None:
    # A server that breaks PEP 3333 and decodes the target as UTF-8 text.
    path = "/管理 x"
    query = "q=管理"

    for _ in range(4):
        call(middleware, path=path, query=query)

    page = call(middleware, path=path, query=query)

    assert b'value="/%E7%AE%A1%E7%90%86%20x?q=%E7%AE%A1%E7%90%86"' in page.body


def test_serves_a_target_with_a_lone_surrogate_instead_of_raising(
    middleware: WsgiMiddleware,
) -> None:
    # A server that breaks PEP 3333 and decodes the target with surrogatepass.
    assert call(middleware, path="/a\ud800b", query="q=\ud800").status == "200 OK"


def test_records_the_verdict_and_inspects_a_request_once(site: ProtectedSite) -> None:
    environs: list[WSGIEnvironment] = []

    def recording(environ: WSGIEnvironment, start_response: StartResponse) -> Iterable[bytes]:
        environs.append(environ)
        return app(environ, start_response)

    twice = WsgiMiddleware(WsgiMiddleware(recording, site.guard), site.guard)

    for _ in range(3):
        assert call(twice).body == b"hello"

    assert environs[0][Guard.VERDICT].is_allowed()
    assert call(twice).status == "403 Forbidden"  # the 4th request, counted once each time


def test_asks_a_guard_source_for_the_guard_in_force_on_every_request(site: ProtectedSite) -> None:
    calls: list[Guard] = []

    def current() -> Guard:
        calls.append(site.guard)
        return site.guard

    middleware = WsgiMiddleware(app, current)

    call(middleware)
    call(middleware)

    assert len(calls) == 2


def test_reads_the_session_and_the_client_behind_a_trusted_proxy(site: ProtectedSite) -> None:
    sessions: list[str | None] = []

    def session_id(environ: object) -> str | None:
        sessions.append("s1")
        return "s1"

    middleware = WsgiMiddleware(app, site.guard, VisitorFactory(["10.0.0.1"]), session_id)
    site.ban("198.51.100.7")

    answer = call(middleware, ip="10.0.0.1", HTTP_X_FORWARDED_FOR="198.51.100.7")

    assert answer.status == "403 Forbidden"
    assert sessions == ["s1"]


def test_refuses_a_request_without_a_client_address(middleware: WsgiMiddleware) -> None:
    with pytest.raises(ValueError):  # noqa: PT011 -- VisitorFactory's message
        call(middleware, ip="")


def test_reads_the_client_from_a_proxy_on_a_unix_socket(site: ProtectedSite) -> None:
    middleware = WsgiMiddleware(app, site.guard, VisitorFactory(trust_unix_socket=True))
    site.ban("198.51.100.7")

    assert call(middleware, ip="", HTTP_X_FORWARDED_FOR="198.51.100.7").status == "403 Forbidden"
    assert call(middleware, ip="", HTTP_X_FORWARDED_FOR="198.51.100.8").status == "200 OK"
