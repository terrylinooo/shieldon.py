"""Psr18EdgeHttpTest.php: UrllibEdgeHttp, an EdgeHttp on any HttpClient."""

import socket
import threading
from collections.abc import Callable, Iterator

import pytest
from tests.fakes.fake_http_client import FakeHttpClient

from shieldon.edge.edge_sync_failed import EdgeSyncFailed
from shieldon.edge.urllib_edge_http import UrllibEdgeHttp
from shieldon.http_client.errors import (
    HttpClientError,
    NetworkError,
    RequestError,
    ResponseTooLarge,
)
from shieldon.http_client.message import HttpResponse

EDGE_TOKEN = "Bearer edge-secret-token-0123456789"  # noqa: S105 - a test token


def edge_failure(run: Callable[[], object]) -> EdgeSyncFailed:
    with pytest.raises(EdgeSyncFailed) as raised:
        run()

    assert "edge-secret-token" not in str(raised.value)
    # Dropped, not even chained: the client's exception may quote the request.
    assert raised.value.__cause__ is None
    assert raised.value.__context__ is None

    return raised.value


def test_sends_the_method_headers_and_body_and_returns_the_answer_whatever_its_status() -> None:
    client = FakeHttpClient(
        HttpResponse(
            409,
            (("ETag", 'W/"7"'), ("X-Multi", "a"), ("X-Multi", "b")),
            b'{"error":"conflict"}',
        )
    )

    response = UrllibEdgeHttp(client).send(
        "Azure",
        "PUT",
        "https://management.azure.com/x?api-version=1",
        {"Authorization": EDGE_TOKEN, "If-Match": 'W/"6"'},
        '{"a":1}',
    )
    request = client.requests[0]

    assert request.method == "PUT"
    assert request.url == "https://management.azure.com/x?api-version=1"
    assert request.header("Authorization") == EDGE_TOKEN
    assert request.header("If-Match") == 'W/"6"'
    assert request.body == b'{"a":1}'
    assert response.status == 409
    assert response.body == '{"error":"conflict"}'
    assert response.header("etag") == 'W/"7"'
    assert response.headers["x-multi"] == "a, b"


def test_sends_no_body_when_there_is_none() -> None:
    client = FakeHttpClient(HttpResponse(200, (), b"ok"))

    UrllibEdgeHttp(client).send("Cloudflare", "GET", "https://api.cloudflare.com/client/v4/x")

    assert client.requests[0].body == b""
    assert client.requests[0].headers == ()


@pytest.mark.parametrize(
    ("error", "message"),
    [
        pytest.param(
            NetworkError("cURL error 6 with " + EDGE_TOKEN),
            "Cloudflare could not be reached (network error).",
            id="network",
        ),
        pytest.param(
            RequestError("Invalid " + EDGE_TOKEN),
            "Cloudflare could not be reached (request refused by the HTTP client).",
            id="request",
        ),
        pytest.param(
            type("", (HttpClientError,), {})(EDGE_TOKEN),
            "Cloudflare could not be reached.",
            id="anonymous",
        ),
        pytest.param(
            LookupError(EDGE_TOKEN), "Cloudflare could not be reached (LookupError).", id="named"
        ),
    ],
)
def test_reports_what_kind_of_client_error_it_was_never_its_message(
    error: Exception, message: str
) -> None:
    e = edge_failure(
        lambda: UrllibEdgeHttp(FakeHttpClient(error)).send(
            "Cloudflare", "GET", "https://api.cloudflare.com/", {"Authorization": EDGE_TOKEN}
        )
    )

    assert str(e) == message


@pytest.mark.parametrize(
    ("url", "headers"),
    [
        pytest.param("https://x:99999/" + EDGE_TOKEN, {}, id="a port out of range"),
        pytest.param("https://x/", {"Authorization": EDGE_TOKEN + "\r\nX: y"}, id="a line break"),
        pytest.param("https://x/", {"Bad Name": EDGE_TOKEN}, id="a header name with a space"),
        pytest.param("https://x/", {"X": EDGE_TOKEN + "\x01"}, id="a control character"),
        pytest.param("https://x/", {"X": EDGE_TOKEN + "\x7f"}, id="DEL"),
    ],
)
def test_reports_a_request_it_cannot_build(url: str, headers: dict[str, str]) -> None:
    client = FakeHttpClient()

    e = edge_failure(lambda: UrllibEdgeHttp(client).send("Cloudflare", "GET", url, headers))

    assert str(e) == "Cloudflare: the request could not be built; check the settings."
    assert client.requests == []


def test_reads_a_stream_that_hands_out_a_few_bytes_at_a_time(
    one_shot_server: Callable[[bytes], str],
) -> None:
    url = one_shot_server(
        b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n"
        b'4\r\n{"a"\r\n3\r\n:1}\r\n0\r\n\r\n'
    )

    response = UrllibEdgeHttp().send("Cloudflare", "GET", url)

    assert response.body == '{"a":1}'
    assert response.json() == {"a": 1}


def test_refuses_an_answer_longer_than_it_reads() -> None:
    client = FakeHttpClient(HttpResponse(200, (), b"a" * (UrllibEdgeHttp.MAX_BODY + 1)))

    e = edge_failure(lambda: UrllibEdgeHttp(client).send("Cloudflare", "GET", "https://x/"))

    assert str(e) == (
        f"Cloudflare gave an unexpected answer: an answer longer than {UrllibEdgeHttp.MAX_BODY}"
        " bytes."
    )


def test_refuses_an_answer_longer_than_the_default_client_reads(
    one_shot_server: Callable[[bytes], str],
) -> None:
    length = UrllibEdgeHttp.MAX_BODY + 1
    url = one_shot_server(
        f"HTTP/1.1 200 OK\r\nContent-Length: {length}\r\nConnection: close\r\n\r\n".encode()
        + b"a" * length
    )

    e = edge_failure(lambda: UrllibEdgeHttp().send("Cloudflare", "GET", url))

    assert str(e) == (
        f"Cloudflare gave an unexpected answer: an answer longer than {UrllibEdgeHttp.MAX_BODY}"
        " bytes."
    )


def test_refuses_an_answer_longer_than_another_client_reads() -> None:
    client = FakeHttpClient(ResponseTooLarge(1024))

    e = edge_failure(lambda: UrllibEdgeHttp(client).send("Cloudflare", "GET", "https://x/"))

    assert str(e) == "Cloudflare gave an unexpected answer: an answer longer than 1024 bytes."


def test_reports_an_answer_it_cannot_read(one_shot_server: Callable[[bytes], str]) -> None:
    url = one_shot_server(b'HTTP/1.1 200 OK\r\nContent-Length: 100\r\n\r\n{"a"')

    e = edge_failure(lambda: UrllibEdgeHttp().send("Cloudflare", "GET", url))

    assert str(e) == "Cloudflare could not be reached (network error)."


# -- Python-only cases ---------------------------------------------------------


def test_sends_a_header_value_with_a_tab_or_beyond_ascii() -> None:
    client = FakeHttpClient(HttpResponse(200, (), b"{}"))

    UrllibEdgeHttp(client).send("Cloudflare", "GET", "https://x/", {"X": "a\tb \u00e9"})

    assert client.requests[0].headers == (("X", "a\tb \u00e9"),)


def test_keeps_bytes_that_are_not_utf8_as_they_came() -> None:
    client = FakeHttpClient(HttpResponse(200, (), b'{"a":"\xff"}'))

    response = UrllibEdgeHttp(client).send("Cloudflare", "GET", "https://x/")

    assert response.body.encode("utf-8", "surrogateescape") == b'{"a":"\xff"}'
    assert response.json() is None


@pytest.fixture
def one_shot_server() -> Iterator[Callable[[bytes], str]]:
    """A server on the loopback address that answers one request with the given bytes."""
    threads: list[threading.Thread] = []
    listeners: list[socket.socket] = []

    def start(answer: bytes) -> str:
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        listeners.append(listener)

        def serve() -> None:
            connection, _ = listener.accept()
            with connection:
                connection.recv(65536)
                connection.sendall(answer)

        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        threads.append(thread)

        return f"http://127.0.0.1:{listener.getsockname()[1]}/"

    yield start

    for thread in threads:
        thread.join(5)

    for listener in listeners:
        listener.close()
