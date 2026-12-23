"""AsgiPanel: the panel as an ASGI application, alone or mounted."""

import asyncio
from dataclasses import dataclass, field
from typing import Any

from tests.fakes.panels import make_panel, signed_in

from shieldon.http.visitor_factory import VisitorFactory
from shieldon.panel.asgi import AsgiPanel, Message, Scope
from shieldon.panel.options import PanelOptions
from shieldon.panel.panel import Panel
from shieldon.panel.request import PanelRequest
from shieldon.panel.response import PanelResponse


@dataclass
class Answer:
    status: int = 0
    headers: list[tuple[bytes, bytes]] = field(default_factory=list)
    body: bytes = b""
    sent: list[Message] = field(default_factory=list)

    def header(self, name: bytes) -> bytes | None:
        return next((value for key, value in self.headers if key == name), None)


@dataclass
class Recording:
    """A Panel stand-in that keeps the request it was handed."""

    panel: Panel
    requests: list[PanelRequest] = field(default_factory=list)

    @property
    def options(self) -> PanelOptions:
        return self.panel.options

    def handle(self, request: PanelRequest) -> PanelResponse:
        self.requests.append(request)
        return self.panel.handle(request)


def scope(path: str = "/shieldon/login", /, **extra: Any) -> Scope:
    return {
        "type": "http",
        "method": "GET",
        "path": path,
        "query_string": b"",
        "headers": [(b"accept", b"text/html")],
        "client": ("127.0.0.1", 50000),
        **extra,
    }


def call(app: AsgiPanel, request: Scope, *chunks: Message) -> Answer:
    answer = Answer()
    messages = list(chunks) or [{"type": "http.request", "body": b"", "more_body": False}]

    async def receive() -> Message:
        return messages.pop(0) if messages else {"type": "http.disconnect"}

    async def send(message: Message) -> None:
        answer.sent.append(message)

        if message["type"] == "http.response.start":
            answer.status = message["status"]
            answer.headers = list(message["headers"])
        elif message["type"] == "http.response.body":
            answer.body += message["body"]

    asyncio.run(app(request, receive, send))

    return answer


def recording(**options: Any) -> tuple[AsgiPanel, Recording]:
    panel, _ = make_panel(**options)
    app = AsgiPanel(panel)
    spy = Recording(panel)
    app._panel = spy  # type: ignore[assignment]
    return app, spy


def test_serves_the_shell_with_its_length() -> None:
    panel, _ = make_panel()
    app = AsgiPanel(panel)
    answer = call(app, scope())

    assert app.panel is panel
    assert answer.status == 200
    assert answer.header(b"content-type") == b"text/html; charset=utf-8"
    assert answer.header(b"content-length") == str(len(answer.body)).encode()
    assert answer.header(b"x-frame-options") == b"DENY"
    assert b'id="shieldon-panel-config"' in answer.body


def test_builds_a_panel_from_options() -> None:
    panel, _ = make_panel()

    assert call(AsgiPanel(panel.options), scope()).status == 200


def test_answers_head_without_a_body() -> None:
    panel, _ = make_panel()
    get = call(AsgiPanel(panel), scope())
    head = call(AsgiPanel(panel), scope(method="HEAD"))

    assert head.status == 200
    assert head.body == b""
    assert head.header(b"content-length") == get.header(b"content-length")


def test_finds_its_path_under_a_mount_point() -> None:
    panel, _ = make_panel()
    cookie = signed_in(panel, "ada")
    headers = [(b"cookie", f"shieldon_session={cookie}".encode())]
    app = AsgiPanel(panel)

    # Starlette's Mount: the whole path, with root_path the mount point.
    assert call(app, scope("/shieldon/rules", root_path="/shieldon", headers=headers)).status == 200
    # A server that leaves the root_path out of the path.
    assert call(app, scope("/rules", root_path="/shieldon/", headers=headers)).status == 200
    assert call(app, scope("/", root_path="/shieldon", headers=headers)).status == 200
    assert call(app, scope("/shieldon", root_path="/shieldon", headers=headers)).status == 200
    assert call(app, scope("/other")).status == 404


def test_hands_the_panel_the_request_as_sent() -> None:
    app, spy = recording(visitors=VisitorFactory(["10.0.0.1"]))
    call(
        app,
        scope(
            "/shieldon/logo",
            method="post",
            query_string=b"v=1&v=2&empty=",
            headers=[
                (b"Accept", b"text/html"),
                (b"X-Forwarded-For", b"203.0.113.9"),
                (b"Cookie", b"a=1"),
                (b"Cookie", b"b=2"),
            ],
            client=("10.0.0.1", 1),
        ),
        {"type": "http.request", "body": b"ab", "more_body": True},
        {"type": "http.request", "body": b"cd"},
    )
    (request,) = spy.requests

    assert request.method == "POST"
    assert request.path == "/shieldon/logo"
    assert request.query == {"v": "1", "empty": ""}
    assert request.headers["cookie"] == "a=1, b=2"
    assert request.body == b"abcd"
    assert request.client_ip == "203.0.113.9"


def test_reads_no_more_than_one_byte_past_the_limit() -> None:
    app, spy = recording()
    chunk = b"x" * (Panel.MAX_BODY // 2 + 1)
    answer = call(
        app,
        scope(method="POST"),
        {"type": "http.request", "body": chunk, "more_body": True},
        {"type": "http.request", "body": chunk, "more_body": True},
        {"type": "http.request", "body": chunk, "more_body": True},
    )

    assert answer.status == 413
    assert len(spy.requests[0].body) == Panel.MAX_BODY + 1


def test_stops_reading_at_a_disconnect_and_without_a_client() -> None:
    app, spy = recording()
    call(app, scope(client=None, headers=None), {"type": "http.disconnect"})

    assert spy.requests[0].body == b""
    assert spy.requests[0].client_ip == ""
    assert spy.requests[0].method == "GET"


def test_answers_the_lifespan_and_refuses_a_websocket() -> None:
    panel, _ = make_panel()
    app = AsgiPanel(panel)
    lifespan = call(
        app,
        {"type": "lifespan"},
        {"type": "lifespan.startup"},
        {"type": "lifespan.other"},
        {"type": "lifespan.shutdown"},
    )
    websocket = call(app, {"type": "websocket", "path": "/shieldon"}, {"type": "websocket.connect"})

    assert [message["type"] for message in lifespan.sent] == [
        "lifespan.startup.complete",
        "lifespan.shutdown.complete",
    ]
    assert websocket.sent == [{"type": "websocket.close", "code": 1000}]


def test_falls_back_to_the_root_path_and_get() -> None:
    app, spy = recording()
    request = scope()
    del request["method"]
    request["path"] = ""
    call(app, request)

    assert spy.requests[0].path == "/"
    assert spy.requests[0].method == "GET"
