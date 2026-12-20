"""Sends an HTTP request and returns the response (PHP: PSR-18 ClientInterface)."""

from typing import Protocol

from shieldon.http_client.message import HttpRequest, HttpResponse


class HttpClient(Protocol):
    """Sends an HTTP request and returns the response (PSR-18 ``ClientInterface``).

    ``UrllibClient`` is the default; inject your own to use another library
    or a fake in tests. Every status is a response, never an error; an
    implementation raises ``HttpClientError`` (or ``NetworkError`` /
    ``RequestError``) only when no response came back, and bounds each
    request with a timeout.
    """

    def send(self, request: HttpRequest) -> HttpResponse:
        """Send ``request`` and return the response, without following redirects."""
