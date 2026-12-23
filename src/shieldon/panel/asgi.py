"""The admin panel as an ASGI application (ASGI 3)."""

import asyncio
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any, final
from urllib.parse import parse_qsl

from shieldon.http.visitor_factory import VisitorFactory
from shieldon.panel.options import PanelOptions
from shieldon.panel.panel import Panel
from shieldon.panel.request import PanelRequest

type Scope = MutableMapping[str, Any]
type Message = MutableMapping[str, Any]
type Receive = Callable[[], Awaitable[Message]]
type Send = Callable[[Message], Awaitable[None]]


@final
class AsgiPanel:
    """The admin panel as an ASGI application, with no framework.

    Mount it under the panel's path (``PanelOptions.path``, ``/shieldon``)
    with your framework's mount (Starlette's ``Mount``, FastAPI's
    ``app.mount``), or serve it alone: it finds its path in the request's
    whole path, ``root_path`` included, and answers 404 outside it.

    The panel's stores are synchronous, so each request runs in a worker
    thread (``asyncio.to_thread()``) and never blocks the event loop. The
    lifespan protocol is answered (there is nothing to start); a WebSocket
    is refused.
    """

    __slots__ = ("_panel",)

    def __init__(self, panel: Panel | PanelOptions) -> None:
        self._panel = panel if isinstance(panel, Panel) else Panel(panel)

    @property
    def panel(self) -> Panel:
        return self._panel

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        kind = scope.get("type")

        if kind == "lifespan":
            await _lifespan(receive, send)
            return

        if kind != "http":
            await receive()  # websocket.connect
            await send({"type": "websocket.close", "code": 1000})
            return

        request = await self._request(scope, receive)
        response = await asyncio.to_thread(self._panel.handle, request)
        headers = [
            *(
                (name.lower().encode("latin-1"), value.encode("latin-1"))
                for name, value in response.headers
            ),
            (b"content-length", str(len(response.body)).encode("latin-1")),
        ]

        await send({"type": "http.response.start", "status": response.status, "headers": headers})
        await send(
            {
                "type": "http.response.body",
                "body": b"" if request.method == "HEAD" else response.body,
            }
        )

    async def _request(self, scope: Scope, receive: Receive) -> PanelRequest:
        headers: dict[str, str] = {}

        for name, value in scope.get("headers") or ():
            key = bytes(name).decode("latin-1").lower()
            text = bytes(value).decode("latin-1")
            headers[key] = f"{headers[key]}, {text}" if key in headers else text

        client = scope.get("client")
        remote = str(client[0]) if client else ""
        query: dict[str, str] = {}

        for key, value in parse_qsl(
            bytes(scope.get("query_string") or b"").decode("latin-1"), True
        ):
            query.setdefault(key, value)

        return PanelRequest(
            method=str(scope.get("method", "GET")).upper(),
            path=_path(scope),
            query=query,
            headers=headers,
            body=await _body(receive),
            client_ip=VisitorFactory.of(self._panel.options.visitors).client_ip_from(
                remote, headers
            ),
        )


def _path(scope: Scope) -> str:
    """The whole path: ``path``, with the ``root_path`` before it when a server leaves it out."""
    path = str(scope.get("path") or "/")
    root = str(scope.get("root_path") or "").rstrip("/")

    if root and path != root and not path.startswith(root + "/"):
        return root + path

    return path


async def _body(receive: Receive) -> bytes:
    """The body, up to one byte past ``Panel.MAX_BODY`` (which the panel refuses)."""
    body = b""

    while len(body) <= Panel.MAX_BODY:
        message = await receive()

        if message.get("type") != "http.request":
            break

        body += bytes(message.get("body", b""))

        if not message.get("more_body", False):
            break

    return body[: Panel.MAX_BODY + 1]


async def _lifespan(receive: Receive, send: Send) -> None:
    while True:
        message = await receive()

        if message.get("type") == "lifespan.startup":
            await send({"type": "lifespan.startup.complete"})
        elif message.get("type") == "lifespan.shutdown":
            await send({"type": "lifespan.shutdown.complete"})
            return
