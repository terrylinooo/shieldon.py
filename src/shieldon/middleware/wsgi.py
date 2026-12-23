"""The firewall as WSGI middleware (PEP 3333)."""

from collections.abc import Iterable
from http import HTTPStatus
from typing import final
from urllib.parse import quote
from wsgiref.types import StartResponse, WSGIApplication, WSGIEnvironment

from shieldon.http._uri import PATH_SAFE, QUERY_SAFE, native_bytes
from shieldon.http.visitor_factory import VisitorFactory, VisitorSource
from shieldon.middleware.guard import Guard, GuardSource, SessionId


@final
class WsgiMiddleware:
    """The firewall in front of a WSGI application.

    Every request is inspected; an allowed one goes on to ``app`` untouched,
    any other gets the answer of ``guard`` (a block page, or the CAPTCHA).
    The challenge form (a POST to ``Guard.CHALLENGE_PATH`` below
    SCRIPT_NAME) is answered by ``guard`` without being inspected, and is
    the only request whose body is read, when it is small enough.

    ``guard`` is a Guard, or a function returning the one in force, called
    once per request (to apply settings changed at run time). The verdict
    is put in ``environ["shieldon.verdict"]`` (``Guard.VERDICT``) for the
    application, and a request that already holds one (the middleware
    wrapped twice) is not inspected again.

    ``visitors`` builds the Visitor from the environ: give it your trusted
    proxies (or ``VisitorFactory.for_edge()``), or a function returning
    the one in force (``Setup.visitors()``, which follows the edge ranges
    the panel edits), or the client IP is
    REMOTE_ADDR. ``session_id`` reads the visitor's session id from the
    environ, for the session filters. A request without a client address
    (REMOTE_ADDR) raises ValueError, as the PHP front controller does: the
    firewall cannot work without one (behind a proxy on a Unix socket, see
    ``VisitorFactory(trust_unix_socket=True)``).
    """

    __slots__ = ("_app", "_guard", "_session_id", "_visitors")

    def __init__(
        self,
        app: WSGIApplication,
        guard: GuardSource,
        visitors: VisitorSource | None = None,
        session_id: SessionId | None = None,
    ) -> None:
        self._app = app
        self._guard = guard
        self._visitors: VisitorSource = visitors or VisitorFactory()
        self._session_id = session_id

    def __call__(self, environ: WSGIEnvironment, start_response: StartResponse) -> Iterable[bytes]:
        if Guard.VERDICT in environ:
            return self._app(environ, start_response)

        guard = Guard.of(self._guard)
        session = None if self._session_id is None else self._session_id(environ)
        visitor = VisitorFactory.of(self._visitors).from_wsgi_environ(environ, session)
        method = str(environ.get("REQUEST_METHOD", "GET"))
        base = _encoded_path(str(environ.get("SCRIPT_NAME", "")))

        if guard.is_challenge_form(method, str(environ.get("PATH_INFO", ""))):
            response = guard.answer(visitor, _form(environ), base)
        else:
            verdict = guard.inspect(visitor)
            environ[Guard.VERDICT] = verdict

            if verdict.is_allowed():
                return self._app(environ, start_response)

            response = guard.respond(visitor, verdict, _target(environ), base)

        start_response(
            f"{response.status} {HTTPStatus(response.status).phrase}",
            [*response.headers, ("Content-Length", str(len(response.body)))],
        )

        return [response.body]


def _form(environ: WSGIEnvironment) -> dict[str, str]:
    try:
        length = int(str(environ.get("CONTENT_LENGTH") or "0"))
    except ValueError:
        return {}

    if length <= 0 or length > Guard.MAX_FORM_BYTES:
        return {}

    body = environ["wsgi.input"].read(length)

    return Guard.parse_form(body, str(environ.get("CONTENT_TYPE", "")))


def _encoded_path(native: str) -> str:
    """A decoded WSGI path (PEP 3333: its bytes as latin-1) encoded back."""
    return quote(native_bytes(native), safe=PATH_SAFE)


def _target(environ: WSGIEnvironment) -> str:
    """The path and query the visitor asked for, from the decoded path encoded back.

    The query keeps its escapes as sent; its other bytes are encoded.
    """
    path = _encoded_path(str(environ.get("SCRIPT_NAME", "")) + str(environ.get("PATH_INFO", "")))
    query = str(environ.get("QUERY_STRING", ""))
    encoded = quote(native_bytes(query), safe=QUERY_SAFE + "%")

    return f"{path or '/'}?{encoded}" if encoded else path or "/"
