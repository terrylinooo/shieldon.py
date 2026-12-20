"""UrllibClient: the default HttpClient, against a server on the loopback address."""

import http.server
import socket
import threading
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from typing import ClassVar

import pytest

from shieldon.captcha.urllib_form_poster import UrllibFormPoster
from shieldon.http_client.errors import (
    HttpClientError,
    NetworkError,
    RequestError,
    ResponseTooLarge,
)
from shieldon.http_client.message import HttpRequest
from shieldon.http_client.urllib_client import UrllibClient


class _Handler(http.server.BaseHTTPRequestHandler):
    seen: ClassVar[list[tuple[str, str, dict[str, str], bytes]]] = []

    def log_message(self, format: str, *args: object) -> None:
        """Quiet."""

    def _record(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        self.seen.append((self.command, self.path, dict(self.headers.items()), body))

    def do_GET(self) -> None:
        self._record()
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/elsewhere")
            self.end_headers()
            return
        if self.path == "/error":
            self._send(503, b'{"error":true}')
            return
        if self.path == "/large":
            self._send(200, b"x" * 2048)
            return
        self._send(200, b"hello")

    def do_POST(self) -> None:
        self._record()
        self._send(201, b'{"ok":true}')

    def _send(self, status: int, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("X-Test", "a")
        self.send_header("X-Test", "b")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture
def server() -> Iterator[str]:
    _Handler.seen.clear()
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


@pytest.fixture
def raw_server() -> Iterator[Callable[..., str]]:
    """A server that answers one connection with the given bytes, then hangs up.

    With ``stall=True`` it keeps the connection open, silent, until the test ends.
    """
    sockets: list[socket.socket] = []
    done = threading.Event()

    def start(answer: bytes, *, stall: bool = False) -> str:
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        sockets.append(listener)

        def serve() -> None:
            connection, _ = listener.accept()
            with connection:
                connection.recv(65536)
                connection.sendall(answer)
                if stall:
                    done.wait(10)

        threading.Thread(target=serve, daemon=True).start()
        return f"http://127.0.0.1:{listener.getsockname()[1]}"

    yield start
    done.set()
    for listener in sockets:
        listener.close()


def test_sends_a_request_and_returns_the_response(server: str) -> None:
    response = UrllibClient().send(
        HttpRequest(
            "POST",
            f"{server}/verify",
            (
                ("Content-Type", "application/x-www-form-urlencoded"),
                ("x-multi", "1"),
                ("X-Multi", "2"),
            ),
            b"a=1",
        )
    )

    assert response.status == 201
    assert response.body == b'{"ok":true}'
    assert response.header("content-type") == "application/json"
    assert response.header("X-Test") == "a, b"
    assert response.header("X-Missing") is None
    method, path, headers, body = _Handler.seen[0]
    assert (method, path, body) == ("POST", "/verify", b"a=1")
    assert headers["Content-Type"] == "application/x-www-form-urlencoded"
    assert {name.lower(): value for name, value in headers.items()}["x-multi"] == "1, 2"


def test_sends_a_get_without_a_body(server: str) -> None:
    response = UrllibClient().send(HttpRequest("GET", f"{server}/"))

    assert (response.status, response.body) == (200, b"hello")
    assert "Content-Length" not in _Handler.seen[0][2]


def test_returns_an_error_status_as_a_response(server: str) -> None:
    response = UrllibClient().send(HttpRequest("GET", f"{server}/error"))

    assert (response.status, response.body) == (503, b'{"error":true}')


def test_does_not_follow_redirects(server: str) -> None:
    response = UrllibClient().send(HttpRequest("GET", f"{server}/redirect"))

    assert response.status == 302
    assert response.header("Location") == "/elsewhere"
    assert [path for _, path, _, _ in _Handler.seen] == ["/redirect"]


def test_refuses_a_response_larger_than_its_limit(server: str) -> None:
    client = UrllibClient(max_response_bytes=1024)

    with pytest.raises(ResponseTooLarge, match="larger than 1024 bytes") as raised:
        client.send(HttpRequest("GET", f"{server}/large"))

    assert isinstance(raised.value, NetworkError)
    assert raised.value.limit == 1024

    assert UrllibClient(max_response_bytes=2048).send(HttpRequest("GET", f"{server}/large")).body


def test_reports_a_refused_connection_as_a_network_error() -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]

    with pytest.raises(NetworkError, match="URLError") as caught:
        UrllibClient(timeout=2).send(HttpRequest("GET", f"http://127.0.0.1:{port}/"))

    assert f"{port}" not in str(caught.value)


def test_reports_a_garbled_answer_as_a_network_error(raw_server: Callable[..., str]) -> None:
    url = raw_server(b"HELLO THERE\r\n\r\n")

    with pytest.raises(NetworkError, match="BadStatusLine"):
        UrllibClient(timeout=2).send(HttpRequest("GET", url))


def test_reports_a_truncated_error_body_as_a_network_error(
    raw_server: Callable[..., str],
) -> None:
    # The body of a 4xx / 5xx is read inside the same guard as a 2xx body.
    url = raw_server(b"HTTP/1.1 500 Oops\r\nContent-Length: 100\r\n\r\nabc")

    with pytest.raises(NetworkError, match="ended before its Content-Length"):
        UrllibClient(timeout=2).send(HttpRequest("GET", url))


def test_reports_a_truncated_body_as_a_network_error(raw_server: Callable[..., str]) -> None:
    url = raw_server(b"HTTP/1.1 200 OK\r\nContent-Length: 100\r\n\r\nabc")

    with pytest.raises(NetworkError, match="ended before its Content-Length"):
        UrllibClient(timeout=2).send(HttpRequest("GET", url))


def test_reports_a_truncated_chunked_body_as_a_network_error(
    raw_server: Callable[..., str],
) -> None:
    url = raw_server(b"HTTP/1.1 500 Oops\r\nTransfer-Encoding: chunked\r\n\r\n64\r\nabc")

    with pytest.raises(NetworkError, match="IncompleteRead"):
        UrllibClient(timeout=2).send(HttpRequest("GET", url))


def test_reports_a_stalled_error_body_as_a_network_error(
    raw_server: Callable[..., str],
) -> None:
    url = raw_server(b"HTTP/1.1 500 Oops\r\nContent-Length: 100\r\n\r\nabcde", stall=True)

    with pytest.raises(NetworkError, match="TimeoutError"):
        UrllibClient(timeout=0.3).send(HttpRequest("GET", url))


def test_reports_a_timeout_as_a_network_error() -> None:
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)

    try:
        with pytest.raises(NetworkError):
            UrllibClient(timeout=0.2).send(
                HttpRequest("GET", f"http://127.0.0.1:{listener.getsockname()[1]}/")
            )
    finally:
        listener.close()


@pytest.mark.parametrize(
    "url",
    [
        pytest.param("file:///etc/passwd", id="a local file"),
        pytest.param("ftp://example.com/x", id="another scheme"),
        pytest.param("example.com/verify", id="no scheme"),
    ],
)
def test_refuses_schemes_other_than_http_and_https(url: str) -> None:
    with pytest.raises(RequestError, match="Only http and https"):
        UrllibClient().send(HttpRequest("GET", url))


def test_refuses_a_malformed_url() -> None:
    with pytest.raises(RequestError, match="malformed"):
        UrllibClient().send(HttpRequest("GET", "http://[::1/"))


def test_refuses_a_request_urllib_refuses_while_sending(server: str) -> None:
    with pytest.raises(RequestError, match="refused by the HTTP client"):
        UrllibClient().send(HttpRequest("GET", f"{server}/", (("X-Bad", "a\r\nInjected: 1"),)))


@pytest.mark.parametrize(
    ("options", "message"),
    [
        pytest.param({"timeout": 0}, "timeout must be positive", id="no timeout"),
        pytest.param({"max_response_bytes": 0}, "at least 1 byte", id="no body"),
    ],
)
def test_checks_its_options(options: dict[str, float], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        UrllibClient(**options)  # type: ignore[arg-type]


def test_raises_errors_of_one_family() -> None:
    assert issubclass(NetworkError, HttpClientError)
    assert issubclass(RequestError, HttpClientError)
    assert issubclass(urllib.error.HTTPError, urllib.error.URLError)
    assert urllib.request.HTTPRedirectHandler is not None


def test_a_failed_error_body_makes_the_form_poster_answer_none(
    raw_server: Callable[..., str],
) -> None:
    url = raw_server(b"HTTP/1.1 500 Oops\r\nContent-Length: 100\r\n\r\nabcde", stall=True)

    assert UrllibFormPoster(UrllibClient(timeout=0.3)).post(url, {"response": "x"}) is None
