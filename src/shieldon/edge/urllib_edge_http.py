"""An EdgeHttp on any ``HttpClient``."""

import re
from collections.abc import Mapping
from typing import Final, final
from urllib.parse import urlsplit

from shieldon import _php
from shieldon.contracts.http_client import HttpClient
from shieldon.edge.edge_response import EdgeResponse
from shieldon.edge.edge_sync_failed import EdgeSyncFailed
from shieldon.http_client.errors import NetworkError, RequestError, ResponseTooLarge
from shieldon.http_client.message import HttpRequest, HttpResponse
from shieldon.http_client.urllib_client import UrllibClient

# What Guzzle's PSR-7 withHeader() accepts: a name that is an RFC 7230 token,
# and a value of HTAB, SP, visible ASCII and bytes from 0x80 (here: any
# character from U+0080), so no other control character.
_HEADER_NAME: Final = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+")
_HEADER_VALUE: Final = re.compile(r"[\t\x20-\x7e\x80-\U0010ffff]*")


@final
class UrllibEdgeHttp:
    """An EdgeHttp on any ``HttpClient`` (PHP: ``Psr18EdgeHttp``).

    ``UrllibClient`` is the default, with a ten-second timeout (a sync runs
    off the request path), reading at most ``MAX_BODY``; it never follows a
    redirect, so the credentials never follow one to another host. Give
    your own client the same care. Whatever goes wrong becomes an
    EdgeSyncFailed without the headers in it; the client's own exception is
    dropped (not even chained), because clients may quote the request. Only
    its kind is kept.
    """

    # The most of an answer read. A page of a provider's list is far smaller;
    # anything longer is refused rather than kept in memory.
    MAX_BODY: Final = 16 * 1024 * 1024

    # The default client's timeout, in seconds.
    TIMEOUT: Final = 10.0

    __slots__ = ("_client",)

    def __init__(self, client: HttpClient | None = None) -> None:
        """``client``: by default ``UrllibClient`` with ``TIMEOUT``, reading ``MAX_BODY``."""
        self._client: HttpClient = (
            UrllibClient(timeout=self.TIMEOUT, max_response_bytes=self.MAX_BODY)
            if client is None
            else client
        )

    def send(
        self,
        provider: str,
        method: str,
        url: str,
        headers: Mapping[str, str] | None = None,
        body: str = "",
    ) -> EdgeResponse:
        """Send one request and return the answer, whatever its status; raise EdgeSyncFailed."""
        request = _request(method, url, headers or {}, body)

        if request is None:
            raise EdgeSyncFailed.invalid_request(provider)

        response = self._send(request)

        # Raised outside the client's handler, so the client's exception is
        # not even the context of this one.
        if isinstance(response, str):
            raise EdgeSyncFailed.unreachable(provider, response)

        # An int: the client stopped reading at that many bytes, as PHP
        # stops reading the stream at MAX_BODY.
        if isinstance(response, int) or len(response.body) > self.MAX_BODY:
            limit = response if isinstance(response, int) else self.MAX_BODY
            raise EdgeSyncFailed.unexpected(provider, f"an answer longer than {limit} bytes")

        joined: dict[str, str] = {}

        for name, value in response.headers:
            key = _php.lower(name)
            joined[key] = f"{joined[key]}, {value}" if key in joined else value

        return EdgeResponse(
            response.status, response.body.decode("utf-8", "surrogateescape"), joined
        )

    def _send(self, request: HttpRequest) -> HttpResponse | int | str:
        """The client's response, the length it refused to read past, or what went wrong."""
        try:
            return self._client.send(request)
        except ResponseTooLarge as e:
            return e.limit
        except Exception as e:
            return _cause(e)


def _request(method: str, url: str, headers: Mapping[str, str], body: str) -> HttpRequest | None:
    """The request, or None when PSR-17 / PSR-7 would refuse to build it."""
    try:
        # PHP's createRequest() refuses a URL it cannot parse.
        _ = urlsplit(url).port
    except ValueError:
        return None

    for name, value in headers.items():
        if _HEADER_NAME.fullmatch(name) is None or _HEADER_VALUE.fullmatch(value) is None:
            return None

    return HttpRequest(method, url, tuple(headers.items()), _php.utf8_bytes(body))


def _cause(e: Exception) -> str:
    """What went wrong, without the client's message, which may quote the request."""
    if isinstance(e, NetworkError):
        return "network error"

    if isinstance(e, RequestError):
        return "request refused by the HTTP client"

    # Only the class name is kept, never the message.
    return type(e).__name__
