"""The admin panel as a WSGI application (PEP 3333)."""

from collections.abc import Iterable
from http import HTTPStatus
from typing import Final, final
from urllib.parse import parse_qsl
from wsgiref.types import StartResponse, WSGIEnvironment

from shieldon.http._uri import native_bytes
from shieldon.http.visitor_factory import VisitorFactory
from shieldon.panel.options import PanelOptions
from shieldon.panel.panel import Panel
from shieldon.panel.request import PanelRequest


@final
class WsgiPanel:
    """The admin panel as a WSGI application, with no framework.

    Mount it under the panel's path (``PanelOptions.path``, ``/shieldon``),
    with Werkzeug's ``DispatcherMiddleware`` or your server's, or serve it
    alone: it finds its path in ``SCRIPT_NAME`` and ``PATH_INFO`` together,
    and answers 404 outside it.
    """

    __slots__ = ("_panel",)

    def __init__(self, panel: Panel | PanelOptions) -> None:
        self._panel = panel if isinstance(panel, Panel) else Panel(panel)

    @property
    def panel(self) -> Panel:
        return self._panel

    def __call__(self, environ: WSGIEnvironment, start_response: StartResponse) -> Iterable[bytes]:
        request = self._request(environ)
        response = self._panel.handle(request)

        start_response(
            f"{response.status} {_phrase(response.status)}",
            [*response.headers, ("Content-Length", str(len(response.body)))],
        )

        return [b"" if request.method == "HEAD" else response.body]

    def _request(self, environ: WSGIEnvironment) -> PanelRequest:
        headers = {
            key[5:].replace("_", "-").lower(): str(value)
            for key, value in environ.items()
            if key.startswith("HTTP_")
        }

        for key in ("CONTENT_TYPE", "CONTENT_LENGTH"):
            if environ.get(key):
                headers[key.replace("_", "-").lower()] = str(environ[key])

        query: dict[str, str] = {}
        raw_query = native_bytes(str(environ.get("QUERY_STRING", ""))).decode("utf-8", "replace")

        for key, value in parse_qsl(raw_query, True):
            query.setdefault(key, value)

        # PEP 3333: the path's bytes as latin-1; the panel reads it as UTF-8.
        path = str(environ.get("SCRIPT_NAME", "")) + str(environ.get("PATH_INFO", ""))

        return PanelRequest(
            method=str(environ.get("REQUEST_METHOD", "GET")).upper(),
            path=native_bytes(path).decode("utf-8", "replace") or "/",
            query=query,
            headers=headers,
            body=_body(environ),
            client_ip=VisitorFactory.of(self._panel.options.visitors).client_ip_from(
                str(environ.get("REMOTE_ADDR", "")), headers
            ),
        )


def _body(environ: WSGIEnvironment) -> bytes:
    """The body, up to one byte past ``Panel.MAX_BODY`` (which the panel refuses)."""
    try:
        length = int(str(environ.get("CONTENT_LENGTH") or "0"))
    except ValueError:
        return b""

    if length <= 0:
        return b""

    return bytes(environ["wsgi.input"].read(min(length, Panel.MAX_BODY + 1)))


# The statuses the panel answers that HTTPStatus does not name (Laravel's).
_PHRASES: Final = {419: "Page Expired"}


def _phrase(status: int) -> str:
    """The reason phrase of a status line; HTTPStatus has no 419 (CSRF token mismatch)."""
    if status in _PHRASES:
        return _PHRASES[status]

    try:
        return HTTPStatus(status).phrase
    except ValueError:
        return "Unknown"
