"""A WebhookPoster on any ``HttpClient``."""

import json
import re
from collections.abc import Mapping
from typing import Final, final
from urllib.parse import urlsplit

from shieldon.alerts.alert_failed import AlertFailed
from shieldon.contracts.http_client import HttpClient
from shieldon.http_client.errors import NetworkError, RequestError
from shieldon.http_client.message import HttpRequest, HttpResponse
from shieldon.http_client.urllib_client import UrllibClient

# JSON_INVALID_UTF8_SUBSTITUTE: text that is not UTF-8 (lone surrogates, as
# ``surrogateescape`` decodes stray bytes) becomes U+FFFD.
_SURROGATES: Final = re.compile("[\ud800-\udfff]")


@final
class UrllibWebhookPoster:
    """A ``WebhookPoster`` on any ``HttpClient`` (PHP: ``Psr18WebhookPoster``).

    ``UrllibClient`` is the default. Give the client a short timeout (a few
    seconds; ``UrllibClient``'s default is 5): the request that caused the
    alert waits for the answer. Keep redirects off (``UrllibClient`` never
    follows one): a webhook never redirects, and a client that follows one
    would post the alert to another host. A redirect then fails as its 3xx
    status. Whatever goes wrong becomes an ``AlertFailed`` without the URL in
    it; the client's own exception is dropped (not even chained), because
    clients often quote the URL they failed to reach. Only its kind is kept:
    a network error, a refused request, or its class name.
    """

    # The most of an error answer read, for the service's explanation.
    MAX_ERROR_BODY: Final = 4096
    # The most of any answer the default client reads. A webhook answers
    # briefly, but Telegram echoes the message it sent, which in JSON-escaped
    # non-ASCII text can take some 50 KiB; a larger answer is a NetworkError.
    MAX_RESPONSE_BODY: Final = 256 * 1024

    __slots__ = ("_client",)

    def __init__(self, client: HttpClient | None = None) -> None:
        """``client``: by default ``UrllibClient`` reading at most ``MAX_RESPONSE_BODY``."""
        self._client: HttpClient = (
            UrllibClient(max_response_bytes=self.MAX_RESPONSE_BODY) if client is None else client
        )

    def post(self, channel: str, url: str, payload: Mapping[str, object]) -> None:
        """POST ``payload`` as JSON to ``url``; raise ``AlertFailed`` unless the answer is 2xx."""
        request = _request(url, payload)

        if request is None:
            raise AlertFailed.invalid_request(channel)

        response = self._send(request)

        # Raised outside the client's handler, so the client's exception is
        # not even the context of this one.
        if isinstance(response, str):
            raise AlertFailed.unreachable(channel, response)

        if response.status < 200 or response.status >= 300:
            raise AlertFailed.status(channel, response.status, _error_body(response), url)

    def _send(self, request: HttpRequest) -> HttpResponse | str:
        """The client's response, or what went wrong (see ``_cause()``)."""
        try:
            return self._client.send(request)
        except Exception as e:
            return _cause(e)


def _request(url: str, payload: Mapping[str, object]) -> HttpRequest | None:
    try:
        # PHP's createRequest() refuses a URL it cannot parse (the port is
        # parsed lazily).
        _ = urlsplit(url).port
        body = json.dumps(dict(payload), ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    except (ValueError, TypeError, RecursionError):
        return None

    return HttpRequest(
        "POST",
        url,
        (("Content-Type", "application/json"), ("Accept", "application/json")),
        _SURROGATES.sub("�", body).encode("utf-8"),
    )


def _cause(e: Exception) -> str:
    """What went wrong, without the client's message, which may quote the URL."""
    if isinstance(e, NetworkError):
        return "network error"

    if isinstance(e, RequestError):
        return "request refused by the HTTP client"

    # A class with no name stands for PHP's anonymous class.
    return type(e).__name__


def _error_body(response: HttpResponse) -> str:
    """The start of the answer: an error page may be large."""
    return response.body[: UrllibWebhookPoster.MAX_ERROR_BODY].decode("utf-8", "replace")
