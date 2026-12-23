"""WsgiPanel: the panel as a WSGI application, alone or mounted."""

import io
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any
from wsgiref.types import WSGIEnvironment

from tests.fakes.panels import make_panel, signed_in

from shieldon.http.visitor_factory import VisitorFactory
from shieldon.panel.options import PanelOptions
from shieldon.panel.panel import Panel
from shieldon.panel.request import PanelRequest
from shieldon.panel.response import PanelResponse
from shieldon.panel.wsgi import WsgiPanel


@dataclass
class Answer:
    status: str = ""
    headers: list[tuple[str, str]] = field(default_factory=list)
    body: bytes = b""

    def header(self, name: str) -> str | None:
        return next((value for key, value in self.headers if key.lower() == name), None)


@dataclass
class Recording:
    panel: Panel
    requests: list[PanelRequest] = field(default_factory=list)

    @property
    def options(self) -> PanelOptions:
        return self.panel.options

    def handle(self, request: PanelRequest) -> PanelResponse:
        self.requests.append(request)
        return self.panel.handle(request)


def environ(path: str = "/shieldon/login", /, **extra: Any) -> WSGIEnvironment:
    return {
        "REQUEST_METHOD": "GET",
        "SCRIPT_NAME": "",
        "PATH_INFO": path,
        "QUERY_STRING": "",
        "REMOTE_ADDR": "127.0.0.1",
        "HTTP_ACCEPT": "text/html",
        "wsgi.input": io.BytesIO(b""),
        **extra,
    }


def call(app: WsgiPanel, request: WSGIEnvironment) -> Answer:
    answer = Answer()

    def start_response(status: str, headers: list[tuple[str, str]], exc_info: object = None) -> Any:
        answer.status = status
        answer.headers = headers

    chunks: Iterable[bytes] = app(request, start_response)
    answer.body = b"".join(chunks)

    return answer


def recording(**options: Any) -> tuple[WsgiPanel, Recording]:
    panel, _ = make_panel(**options)
    app = WsgiPanel(panel)
    spy = Recording(panel)
    app._panel = spy  # type: ignore[assignment]
    return app, spy


def test_serves_the_shell_with_its_length() -> None:
    panel, _ = make_panel()
    app = WsgiPanel(panel)
    answer = call(app, environ())

    assert app.panel is panel
    assert answer.status == "200 OK"
    assert answer.header("content-length") == str(len(answer.body))
    assert answer.header("x-frame-options") == "DENY"
    assert call(WsgiPanel(panel.options), environ()).status == "200 OK"


def test_answers_head_without_a_body() -> None:
    panel, _ = make_panel()
    head = call(WsgiPanel(panel), environ(REQUEST_METHOD="HEAD"))

    assert head.status == "200 OK"
    assert head.body == b""
    assert int(head.header("content-length") or 0) > 0


def test_finds_its_path_under_a_mount_point() -> None:
    panel, _ = make_panel()
    cookie = f"shieldon_session={signed_in(panel, 'ada')}"
    app = WsgiPanel(panel)

    assert (
        call(app, environ("/rules", SCRIPT_NAME="/shieldon", HTTP_COOKIE=cookie)).status == "200 OK"
    )
    assert call(app, environ("", SCRIPT_NAME="/shieldon", HTTP_COOKIE=cookie)).status == "200 OK"
    assert call(app, environ("/elsewhere")).status == "404 Not Found"


def test_hands_the_panel_the_request_as_sent() -> None:
    app, spy = recording(visitors=VisitorFactory(["10.0.0.1"]))
    call(
        app,
        environ(
            "/shieldon/caf\xc3\xa9",
            REQUEST_METHOD="post",
            QUERY_STRING="v=1&v=2&name=%C3%A9",
            HTTP_X_FORWARDED_FOR="203.0.113.9",
            REMOTE_ADDR="10.0.0.1",
            CONTENT_TYPE="application/json",
            CONTENT_LENGTH="4",
            **{"wsgi.input": io.BytesIO(b"abcdef")},
        ),
    )
    (request,) = spy.requests

    assert request.method == "POST"
    assert request.path == "/shieldon/café"
    assert request.query == {"v": "1", "name": "é"}
    assert request.headers["content-type"] == "application/json"
    assert request.headers["content-length"] == "4"
    assert request.body == b"abcd"
    assert request.client_ip == "203.0.113.9"


def test_reads_no_more_than_one_byte_past_the_limit() -> None:
    app, spy = recording()
    body = b"x" * (Panel.MAX_BODY + 10)
    answer = call(
        app,
        environ(
            REQUEST_METHOD="POST",
            CONTENT_LENGTH=str(len(body)),
            **{"wsgi.input": io.BytesIO(body)},
        ),
    )

    assert answer.status.startswith("413 ")
    assert len(spy.requests[0].body) == Panel.MAX_BODY + 1


def test_reads_no_body_without_a_length() -> None:
    app, spy = recording()

    for length in ["", "0", "-3", "many"]:
        call(app, environ(CONTENT_LENGTH=length, **{"wsgi.input": io.BytesIO(b"abc")}))

    assert [request.body for request in spy.requests] == [b""] * 4


def test_falls_back_to_get_and_the_root() -> None:
    app, spy = recording()
    request = environ()
    del request["REQUEST_METHOD"]
    del request["PATH_INFO"]
    del request["QUERY_STRING"]
    del request["REMOTE_ADDR"]
    call(app, request)

    assert (spy.requests[0].method, spy.requests[0].path) == ("GET", "/")
    assert spy.requests[0].client_ip == ""


class Answering:
    """A panel that answers one status, to check the WSGI status line."""

    def __init__(self, panel: Panel, status: int) -> None:
        self.options = panel.options
        self._status = status

    def handle(self, request: PanelRequest) -> PanelResponse:
        return PanelResponse.json(self._status, {"message": "CSRF token mismatch."})


def test_names_statuses_http_status_does_not() -> None:
    app, spy = recording()

    for status, line in ((419, "419 Page Expired"), (599, "599 Unknown"), (423, "423 Locked")):
        app._panel = Answering(spy.panel, status)  # type: ignore[assignment]

        assert call(app, environ()).status == line
