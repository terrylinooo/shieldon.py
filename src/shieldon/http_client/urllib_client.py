"""The default ``HttpClient``, on ``urllib.request``."""

import http.client
import urllib.error
import urllib.request
from email.message import Message
from typing import IO, Final, final
from urllib.parse import urlsplit

from shieldon.http_client.errors import NetworkError, RequestError
from shieldon.http_client.message import HttpRequest, HttpResponse


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    """Hands a 3xx back as a response instead of following it, as a PSR-18 client may."""

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: Message,
        newurl: str,
    ) -> urllib.request.Request | None:
        return None


@final
class UrllibClient:
    """An ``HttpClient`` on ``urllib.request``, for http and https URLs only.

    Every status comes back as a response (urllib's ``HTTPError`` is turned
    back into one) and redirects are not followed. No response raises
    ``NetworkError`` (no connection, a timeout, a response larger than
    ``max_response_bytes``) or ``RequestError`` (a URL urllib refuses, or a
    scheme other than http and https, so a configured URL can never read a
    local file). Messages name the failure, never the URL, which may hold a
    token. Proxies come from the environment, as for any urllib opener.

    ``timeout`` bounds each socket operation (connecting, and each read), as
    urllib's own timeout does, not the request as a whole: an endpoint that
    sends a byte just within every ``timeout`` keeps the request open longer,
    up to ``max_response_bytes``.
    """

    DEFAULT_MAX_RESPONSE_BYTES: Final = 16 * 1024 * 1024

    __slots__ = ("_max_response_bytes", "_opener", "_timeout")

    def __init__(
        self,
        timeout: float = 5.0,
        max_response_bytes: int = DEFAULT_MAX_RESPONSE_BYTES,
    ) -> None:
        """Raise ValueError when the timeout is not positive or the size limit is below one byte."""
        if timeout <= 0:
            msg = f"The HTTP client timeout must be positive, {timeout} given."
            raise ValueError(msg)
        if max_response_bytes < 1:
            msg = (
                "The HTTP client response limit must be at least 1 byte,"
                f" {max_response_bytes} given."
            )
            raise ValueError(msg)
        self._timeout = timeout
        self._max_response_bytes = max_response_bytes
        self._opener = urllib.request.build_opener(_NoRedirects)

    def send(self, request: HttpRequest) -> HttpResponse:
        """Send ``request``; raise ``NetworkError`` or ``RequestError`` without a response."""
        native = self._request(request)

        try:
            try:
                answer = self._opener.open(native, timeout=self._timeout)
                status = answer.status
            except urllib.error.HTTPError as error:
                # An error status is a response; its body is read below, in
                # the same protected region, so a failed read is a
                # NetworkError as for any other status.
                answer, status = error, error.code

            with answer:
                return self._response(status, answer.headers, answer)
        except (OSError, http.client.HTTPException) as error:
            # URLError, TimeoutError and connection errors are all OSErrors.
            msg = f"The HTTP request failed: {type(error).__name__}."
            raise NetworkError(msg) from error
        except ValueError as error:
            msg = "The HTTP request was refused by the HTTP client."
            raise RequestError(msg) from error

    @staticmethod
    def _request(request: HttpRequest) -> urllib.request.Request:
        try:
            scheme = urlsplit(request.url).scheme.lower()
        except ValueError as error:
            msg = "The HTTP request URL is malformed."
            raise RequestError(msg) from error

        if scheme not in {"http", "https"}:
            msg = "Only http and https URLs can be requested."
            raise RequestError(msg)

        headers: dict[str, str] = {}
        for name, value in request.headers:
            key = name.capitalize()
            headers[key] = f"{headers[key]}, {value}" if key in headers else value

        return urllib.request.Request(  # noqa: S310 - the scheme is checked above
            request.url,
            data=request.body if request.body or request.method != "GET" else None,
            headers=headers,
            method=request.method,
        )

    def _response(self, status: int, headers: Message, body: IO[bytes]) -> HttpResponse:
        data = body.read(self._max_response_bytes + 1)

        if len(data) > self._max_response_bytes:
            msg = f"The HTTP response is larger than {self._max_response_bytes} bytes."
            raise NetworkError(msg)

        # http.client's read(amt) returns what came before the peer hung up,
        # where read() would raise IncompleteRead: compare with the length.
        expected = headers.get("Content-Length", "")
        if expected.isdecimal() and len(data) < int(expected):
            msg = "The HTTP response ended before its Content-Length."
            raise NetworkError(msg)

        return HttpResponse(status, tuple((str(k), str(v)) for k, v in headers.items()), data)
