"""The firewall as ASGI middleware (ASGI 3)."""

import asyncio
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any, Final, final
from urllib.parse import quote

from shieldon.http._uri import PATH_SAFE, QUERY_SAFE
from shieldon.http.visitor_factory import VisitorFactory, VisitorSource
from shieldon.inspection.visitor import Visitor
from shieldon.middleware.guard import Guard, GuardResponse, GuardSource, SessionId

type Scope = MutableMapping[str, Any]
type Message = MutableMapping[str, Any]
type Receive = Callable[[], Awaitable[Message]]
type Send = Callable[[Message], Awaitable[None]]
type AsgiApp = Callable[[Scope, Receive, Send], Awaitable[None]]
# The WebSocket close code for a connection the firewall refuses (RFC 6455: policy violation).
_POLICY_VIOLATION: Final = 1008


@final
class AsgiMiddleware:
    """The firewall in front of an ASGI application.

    HTTP requests and WebSocket handshakes are inspected; anything else (the
    lifespan protocol) goes straight to ``app``. An allowed request goes on
    to ``app`` untouched. Any other HTTP request gets the answer of
    ``guard`` (a block page, or the CAPTCHA); a refused WebSocket is closed
    before it is accepted, which the server answers with 403. The challenge
    form (a POST to ``Guard.CHALLENGE_PATH`` below the ``root_path``) is
    answered by ``guard`` without being inspected, and is the only request
    whose body is read, when it is small enough.

    The core is synchronous, so the inspection and the answer run in a
    worker thread (``asyncio.to_thread()``) and never block the event loop;
    the stores and the CAPTCHA must therefore be safe to use from several
    threads, as Shieldon's are.

    ``guard`` is a Guard, or a function returning the one in force, called
    once per request in a worker thread (to apply settings changed at run
    time). The verdict is put in ``scope["state"]["shieldon.verdict"]``
    (``Guard.VERDICT``; ``request.state`` in Starlette), and a request that
    already holds one (the middleware wrapped twice) is not inspected again.

    ``visitors`` builds the Visitor from the scope: give it your trusted
    proxies (or ``VisitorFactory.for_edge()``), or a function returning
    the one in force (``Setup.visitors()``, which follows the edge ranges
    the panel edits), or the client IP is the
    scope's ``client``. ``session_id`` reads the visitor's session id from
    the scope, for the session filters. A request without a client address
    raises ValueError: the firewall cannot work without one (behind a proxy
    on a Unix socket, see ``VisitorFactory(trust_unix_socket=True)``).
    """

    __slots__ = ("_app", "_guard", "_session_id", "_visitors")

    def __init__(
        self,
        app: AsgiApp,
        guard: GuardSource,
        visitors: VisitorSource | None = None,
        session_id: SessionId | None = None,
    ) -> None:
        self._app = app
        self._guard = guard
        self._visitors: VisitorSource = visitors or VisitorFactory()
        self._session_id = session_id

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        kind = scope.get("type")

        if kind not in {"http", "websocket"}:
            await self._app(scope, receive, send)
            return

        state = scope.setdefault("state", {})

        if Guard.VERDICT in state:
            await self._app(scope, receive, send)
            return

        guard = await self._current_guard()
        visitor = self._visitor(scope)
        base = _base(scope)
        method = str(scope.get("method", "GET"))

        if kind == "http" and guard.is_challenge_form(method, _app_path(scope)):
            form = await _form(scope, receive)
            await _send(send, await asyncio.to_thread(guard.answer, visitor, form, base))
            return

        verdict = await asyncio.to_thread(guard.inspect, visitor)
        state[Guard.VERDICT] = verdict

        if verdict.is_allowed():
            await self._app(scope, receive, send)
            return

        if kind == "websocket":
            await receive()  # websocket.connect
            await send({"type": "websocket.close", "code": _POLICY_VIOLATION})
            return

        response = await asyncio.to_thread(guard.respond, visitor, verdict, _target(scope), base)

        await _send(send, response)

    async def _current_guard(self) -> Guard:
        if isinstance(self._guard, Guard):
            return self._guard

        return await asyncio.to_thread(self._guard)

    def _visitor(self, scope: Scope) -> Visitor:
        session = None if self._session_id is None else self._session_id(scope)

        return VisitorFactory.of(self._visitors).from_asgi_scope(scope, session)


async def _form(scope: Scope, receive: Receive) -> dict[str, str]:
    body = b""

    while True:
        message = await receive()

        if message.get("type") != "http.request":
            return {}

        body += bytes(message.get("body", b""))

        if len(body) > Guard.MAX_FORM_BYTES:
            return {}

        if not message.get("more_body", False):
            break

    content_type = ""
    for name, value in scope.get("headers") or ():
        if bytes(name).lower() == b"content-type":
            content_type = bytes(value).decode("latin-1")

    return Guard.parse_form(body, content_type)


def _encoded(path: str) -> str:
    return quote(path.encode("utf-8", "surrogateescape"), safe=PATH_SAFE)


def _base(scope: Scope) -> str:
    """The mount point (``root_path``), percent-encoded, without a trailing "/"."""
    return _encoded(str(scope.get("root_path") or "")).rstrip("/")


def _below(path: str, root: str) -> bool:
    return path == root or path.startswith(root + "/")


def _app_path(scope: Scope) -> str:
    """The decoded path below the mount point: ``path`` without the ``root_path``."""
    path = str(scope.get("path") or "")
    root = str(scope.get("root_path") or "").rstrip("/")

    return (path[len(root) :] or "/") if root and _below(path, root) else path


def _target(scope: Scope) -> str:
    """The path from the site's root and the query the visitor asked for, as sent.

    ``raw_path`` does not hold the ``root_path`` a proxy stripped (it is the
    path the server received), so the ``root_path`` is put before it; and
    before ``path`` too, from a server that leaves it out there.
    """
    raw_path = scope.get("raw_path")
    root = _base(scope)

    if isinstance(raw_path, bytes) and raw_path:
        path = quote(raw_path, safe=PATH_SAFE + "%")
    else:
        path = _encoded(str(scope.get("path") or ""))

    if root and not _below(path, root):
        path = root + path

    query = quote(bytes(scope.get("query_string") or b""), safe=QUERY_SAFE + "%")
    path = path or "/"

    return f"{path}?{query}" if query else path


async def _send(send: Send, response: GuardResponse) -> None:
    headers = [
        *(
            (name.lower().encode("latin-1"), value.encode("latin-1"))
            for name, value in response.headers
        ),
        (b"content-length", str(len(response.body)).encode("latin-1")),
    ]

    await send({"type": "http.response.start", "status": response.status, "headers": headers})
    await send({"type": "http.response.body", "body": response.body})
