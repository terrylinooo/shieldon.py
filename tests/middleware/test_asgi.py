"""The ASGI middleware end to end: allowed, banned, and the CAPTCHA solved."""

import asyncio
import sqlite3
import threading
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlencode

import pytest
from tests.fakes.fake_captcha import FakeCaptcha
from tests.fakes.protected_site import ProtectedSite

from shieldon.actions.resolve_challenge import ResolveChallenge
from shieldon.clock.frozen_clock import FrozenClock
from shieldon.firewall import Firewall
from shieldon.http.visitor_factory import VisitorFactory
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.stage import Stage
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.middleware.asgi import AsgiMiddleware, Message, Receive, Scope, Send
from shieldon.middleware.guard import Guard
from shieldon.rules.temporary_bans import TemporaryBans
from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_counter_store import SqlCounterStore
from shieldon.storage.sql.sql_rule_repository import SqlRuleRepository
from shieldon.storage.sql.sql_schema import SqlSchema

FORM = (b"content-type", b"application/x-www-form-urlencoded")


@dataclass
class App:
    """Answers "hello", and records the scopes it was called with."""

    scopes: list[Scope] = field(default_factory=list)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        self.scopes.append(scope)

        if scope["type"] == "http":
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b"hello"})


@dataclass
class Answer:
    status: int = 0
    headers: dict[bytes, bytes] = field(default_factory=dict)
    body: bytes = b""
    sent: list[Message] = field(default_factory=list)


def scope(
    ip: str | None = "192.0.2.10",
    method: str = "GET",
    path: str = "/shop",
    query: bytes = b"",
    headers: list[tuple[bytes, bytes]] | None = None,
    kind: str = "http",
    **extra: Any,
) -> Scope:
    return {
        "type": kind,
        "method": method,
        "path": path,
        "query_string": query,
        "headers": headers or [],
        "client": None if ip is None else (ip, 50000),
        **extra,
    }


def call(middleware: AsgiMiddleware, request: Scope, *chunks: Message) -> Answer:
    answer = Answer()
    messages = list(chunks) or [{"type": "http.request", "body": b"", "more_body": False}]

    async def receive() -> Message:
        return messages.pop(0)

    async def send(message: Message) -> None:
        answer.sent.append(message)

        if message["type"] == "http.response.start":
            answer.status = message["status"]
            answer.headers = dict(message["headers"])
        elif message["type"] == "http.response.body":
            answer.body += message["body"]

    asyncio.run(middleware(request, receive, send))

    return answer


def body(form: dict[str, str], more_body: bool = False) -> Message:
    return {"type": "http.request", "body": urlencode(form).encode(), "more_body": more_body}


@pytest.fixture
def site() -> ProtectedSite:
    return ProtectedSite()


@pytest.fixture
def app() -> App:
    return App()


@pytest.fixture
def middleware(site: ProtectedSite, app: App) -> AsgiMiddleware:
    return AsgiMiddleware(app, site.guard)


def trip(middleware: AsgiMiddleware, path: str = "/shop") -> None:
    for _ in range(4):
        call(middleware, scope(path=path))


def test_lets_an_allowed_request_through_untouched(middleware: AsgiMiddleware, app: App) -> None:
    request = scope()
    answer = call(middleware, request)

    assert answer.status == 200
    assert answer.body == b"hello"
    assert app.scopes == [request]


def test_answers_a_banned_address_with_the_block_page(
    site: ProtectedSite, middleware: AsgiMiddleware, app: App
) -> None:
    site.ban("192.0.2.10")

    answer = call(middleware, scope())

    assert answer.status == 403
    assert b"Access denied" in answer.body
    assert answer.headers[b"content-type"] == b"text/html; charset=utf-8"
    assert answer.headers[b"cache-control"] == b"no-store"
    assert answer.headers[b"content-length"] == str(len(answer.body)).encode()
    assert app.scopes == []


def challenge_form(path: str = Guard.CHALLENGE_PATH, **extra: Any) -> Scope:
    return scope(method="POST", path=path, headers=[FORM], **extra)


def test_challenges_a_visitor_over_the_limit_until_they_solve_the_captcha(
    site: ProtectedSite, middleware: AsgiMiddleware, app: App
) -> None:
    trip(middleware)

    page = call(middleware, scope(query=b"page=2"))

    assert page.status == 403
    assert page.headers[b"retry-after"] == b"3600"
    assert b'action="/shieldon/challenge"' in page.body
    assert b'name="return" value="/shop?page=2"' in page.body

    wrong = call(middleware, challenge_form(), body({"return": "/shop?page=2", "answer": "robot"}))

    assert wrong.status == 422
    assert b"That was not right" in wrong.body

    # The form may come in several chunks.
    solved = call(
        middleware,
        challenge_form(),
        body({"return": "/shop?page=2"}, more_body=True),
        {"type": "http.request", "body": b"&answer=human", "more_body": False},
    )

    assert solved.status == 303
    assert solved.headers[b"location"] == b"/shop?page=2"
    assert call(middleware, scope(query=b"page=2")).body == b"hello"
    assert site.captcha.verified == 2
    assert all(s["path"] != Guard.CHALLENGE_PATH for s in app.scopes)


@pytest.mark.parametrize(
    "chunks",
    [
        pytest.param(
            [{"type": "http.request", "body": b"x" * (Guard.MAX_FORM_BYTES + 1)}], id="too large"
        ),
        pytest.param([{"type": "http.disconnect"}], id="disconnected"),
    ],
)
def test_reads_no_form_it_cannot_take(
    site: ProtectedSite, middleware: AsgiMiddleware, chunks: list[Message]
) -> None:
    trip(middleware)

    answer = call(middleware, challenge_form(), *chunks)

    assert answer.status == 422
    assert site.captcha.verified == 1


def test_returns_to_the_raw_path_as_sent(site: ProtectedSite, middleware: AsgiMiddleware) -> None:
    trip(middleware)

    page = call(
        middleware,
        scope(raw_path=b"/caf%C3%A9/a%2Fb", path="/café/a/b", query=b"q=caf\xc3\xa9&r=%C3%A9"),
    )

    assert b'value="/caf%C3%A9/a%2Fb?q=caf%C3%A9&amp;r=%C3%A9"' in page.body


def test_returns_to_the_root_without_a_path(
    site: ProtectedSite, middleware: AsgiMiddleware
) -> None:
    trip(middleware, path="")

    page = call(middleware, scope(path=""))

    assert b'name="return" value="/"' in page.body


@pytest.mark.parametrize(
    ("request_path", "raw_path"),
    [
        pytest.param("/api/shop", b"/shop", id="raw path without the root path"),
        pytest.param("/api/shop", b"/api/shop", id="raw path with the root path"),
        pytest.param("/api/shop", None, id="path with the root path"),
        pytest.param("/shop", None, id="path without the root path"),
    ],
)
def test_keeps_the_root_path_a_proxy_stripped(
    site: ProtectedSite, middleware: AsgiMiddleware, request_path: str, raw_path: bytes | None
) -> None:
    extra: dict[str, Any] = {"root_path": "/api"}
    if raw_path is not None:
        extra["raw_path"] = raw_path

    trip(middleware, path=request_path)
    page = call(middleware, scope(path=request_path, **extra))

    assert b'action="/api/shieldon/challenge"' in page.body
    assert b'name="return" value="/api/shop"' in page.body

    solved = call(
        middleware,
        challenge_form(root_path="/api", path="/api/shieldon/challenge"),
        body({"return": "/api/shop", "answer": "human"}),
    )

    assert solved.headers[b"location"] == b"/api/shop"


def test_answers_the_challenge_form_at_the_root_path_itself(
    site: ProtectedSite, middleware: AsgiMiddleware
) -> None:
    trip(middleware)
    form = challenge_form(root_path="/shieldon/challenge", path="/shieldon/challenge")

    # The path below the mount point is "/", not the challenge path.
    assert call(middleware, form, body({"answer": "human"})).status == 403


def test_records_the_verdict_and_inspects_a_request_once(site: ProtectedSite, app: App) -> None:
    twice = AsgiMiddleware(AsgiMiddleware(app, site.guard), site.guard)

    for _ in range(3):
        assert call(twice, scope()).body == b"hello"

    assert app.scopes[0]["state"][Guard.VERDICT].is_allowed()
    assert call(twice, scope()).status == 403


def test_asks_a_guard_source_for_the_guard_in_force_in_a_worker_thread(
    site: ProtectedSite, app: App
) -> None:
    threads: list[threading.Thread] = []

    def current() -> Guard:
        threads.append(threading.current_thread())
        return site.guard

    middleware = AsgiMiddleware(app, current)

    call(middleware, scope())
    call(middleware, scope())

    assert len(threads) == 2
    assert threading.main_thread() not in threads


def test_reads_the_client_from_a_proxy_on_a_unix_socket(site: ProtectedSite, app: App) -> None:
    middleware = AsgiMiddleware(app, site.guard, VisitorFactory(trust_unix_socket=True))
    site.ban("198.51.100.7")
    forwarded = [(b"x-forwarded-for", b"198.51.100.7")]

    assert call(middleware, scope(ip=None, headers=forwarded)).status == 403


def test_passes_the_lifespan_protocol_through(middleware: AsgiMiddleware, app: App) -> None:
    request: Scope = {"type": "lifespan"}

    call(middleware, request, {"type": "lifespan.startup"})

    assert app.scopes == [request]


def test_closes_a_refused_websocket_before_accepting_it(
    site: ProtectedSite, middleware: AsgiMiddleware, app: App
) -> None:
    allowed = call(middleware, scope(kind="websocket"), {"type": "websocket.connect"})
    site.ban("192.0.2.10")
    refused = call(middleware, scope(kind="websocket"), {"type": "websocket.connect"})

    assert allowed.sent == []
    assert len(app.scopes) == 1
    assert refused.sent == [{"type": "websocket.close", "code": 1008}]


class ThreadStage(Stage):
    """Lets every visitor through, and records the thread it ran in."""

    def __init__(self) -> None:
        self.threads: list[threading.Thread] = []

    def inspect(self, visitor: Visitor) -> Verdict | None:
        self.threads.append(threading.current_thread())
        return None


def test_inspects_in_a_worker_thread_so_the_event_loop_never_blocks(app: App) -> None:
    stage = ThreadStage()
    middleware = AsgiMiddleware(app, Guard(Firewall(InspectionPipeline([stage]))))

    call(middleware, scope())

    assert len(stage.threads) == 1
    assert stage.threads[0] is not threading.main_thread()


def test_reads_the_session_and_the_client_behind_a_trusted_proxy(
    site: ProtectedSite, app: App
) -> None:
    scopes: list[object] = []

    def session_id(request: object) -> str | None:
        scopes.append(request)
        return "s1"

    middleware = AsgiMiddleware(app, site.guard, VisitorFactory(["10.0.0.1"]), session_id)
    site.ban("198.51.100.7")
    request = scope(ip="10.0.0.1", headers=[(b"x-forwarded-for", b"198.51.100.7")])

    assert call(middleware, request).status == 403
    assert scopes == [request]


def test_refuses_a_request_without_a_client_address(middleware: AsgiMiddleware) -> None:
    with pytest.raises(ValueError):  # noqa: PT011 -- VisitorFactory's message
        call(middleware, scope(ip=None))


def test_runs_on_the_sql_stores_from_worker_threads_as_the_readme_wires_them(app: App) -> None:
    connection = sqlite3.connect(":memory:", check_same_thread=False)
    db = Database(connection)
    SqlSchema(db).create()
    clock = FrozenClock(1_700_000_000)
    rules = SqlRuleRepository(db, clock)
    counters = SqlCounterStore(db, clock)
    pipeline = InspectionPipeline(
        [RuleListRule(rules, clock), FrequencyFilter(counters, clock, per_minute=3)]
    )
    firewall = Firewall(
        pipeline, temporary_bans=TemporaryBans(rules, clock, seconds=3600), clock=clock
    )
    captcha = FakeCaptcha()
    middleware = AsgiMiddleware(
        app, Guard(firewall, captcha=captcha, resolve=ResolveChallenge(rules, pipeline))
    )

    statuses = [call(middleware, scope()).status for _ in range(4)]
    solved = call(middleware, challenge_form(), body({"answer": "human"}))

    assert statuses == [200, 200, 200, 403]
    assert solved.status == 303
    assert call(middleware, scope()).status == 200
    connection.close()
