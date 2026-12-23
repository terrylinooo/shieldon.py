"""The admin panel: its pages, its logo and its built files, for any server."""

from collections.abc import Callable, Mapping
from typing import Final, final

from shieldon.panel.accounts.accounts import Accounts
from shieldon.panel.assets import PanelAssets
from shieldon.panel.auth.panel_actor import PanelActor
from shieldon.panel.auth.panel_auth import PanelAuth
from shieldon.panel.logo.panel_logo import PanelLogo
from shieldon.panel.options import PanelOptions
from shieldon.panel.request import PanelRequest
from shieldon.panel.response import PanelResponse
from shieldon.panel.routes import ROUTES, PanelRoute
from shieldon.panel.sessions.panel_session import PanelSession
from shieldon.panel.sessions.sessions import Sessions
from shieldon.panel.shell import Shell, ShellBootstrap

_READ: Final = frozenset({"GET", "HEAD"})
# Served logos run nothing: an SVG opened at its address directly is
# sandboxed and may load nothing, and nosniff keeps any logo from being read
# as another type.
LOGO_CSP: Final = "default-src 'none'; style-src 'unsafe-inline'; sandbox"
_NOT_FOUND_PAGE: Final = (
    '<!DOCTYPE html>\n<html lang="en">\n<head><meta charset="utf-8"><title>Not Found</title>'
    "</head>\n<body><h1>404 Not Found</h1></body>\n</html>\n"
)
_NOT_ALLOWED_PAGE: Final = (
    '<!DOCTYPE html>\n<html lang="en">\n<head><meta charset="utf-8">'
    "<title>Method Not Allowed</title></head>\n<body><h1>405 Method Not Allowed</h1></body>\n"
    "</html>\n"
)

type _Signed = Callable[[PanelRequest, PanelSession, PanelActor | None], PanelResponse]


@final
class Panel:
    """The admin panel, for any server: ``handle()`` takes a request and gives the answer.

    ``AsgiPanel`` and ``WsgiPanel`` speak the protocols around it. It
    answers under ``PanelOptions.path`` (``/shieldon``), and 404 outside
    it. What it answers is the contract's (``contracts/panel``): each
    operation is a row of ``routes.ROUTES``, matched and guarded by
    ``_dispatch()``; the paths below are under the panel's:

    - ``GET /login``: the HTML shell, open to guests;
    - ``GET /`` and ``GET /{page}`` (the pages of ``routes.PAGES``): the shell,
      for someone signed in; a guest is sent to ``/login`` (302), or gets
      401 JSON on a request that expects JSON;
    - ``GET /logo``: the uploaded logo, for someone signed in (404 when
      there is none);
    - ``GET /static/...``: the built frontend, for anyone.

    ``HEAD`` is answered as ``GET``. Every answer carries
    ``X-Frame-Options: DENY`` and ``Content-Security-Policy:
    frame-ancestors 'none'``: the panel is never framed. The pages and the
    logo open a session (a cookie with an opaque id; see ``Sessions``).
    """

    __slots__ = ("_accounts", "_assets", "_auth", "_handlers", "_logo", "_options", "_sessions")

    # The largest body taken (a logo of 256 KB, multipart, fits); the ASGI
    # and WSGI apps read no more than one byte past it.
    MAX_BODY: Final = 1_048_576

    def __init__(self, options: PanelOptions, assets: PanelAssets | None = None) -> None:
        self._options = options
        self._assets = assets or PanelAssets()
        self._accounts = Accounts(options.accounts, options.hasher, options.clock)
        self._sessions = Sessions(options.sessions, options.secret_key, options.clock)
        self._auth = PanelAuth(self._accounts, options.clock, options.session_minutes)
        self._logo = PanelLogo(options.logo, options.path, options.logo_url)
        # The handlers the routes name.
        self._handlers: Mapping[str, _Signed] = {"shell": self._shell, "logo": self._show_logo}

    @property
    def options(self) -> PanelOptions:
        return self._options

    @property
    def accounts(self) -> Accounts:
        return self._accounts

    @property
    def sessions(self) -> Sessions:
        return self._sessions

    @property
    def auth(self) -> PanelAuth:
        return self._auth

    def handle(self, request: PanelRequest) -> PanelResponse:
        return self._route(request).with_headers(
            ("X-Frame-Options", "DENY"),
            ("Content-Security-Policy", "frame-ancestors 'none'"),
        )

    def _route(self, request: PanelRequest) -> PanelResponse:
        if len(request.body) > self.MAX_BODY:
            return PanelResponse.json(413, {"message": "The request is too large."})

        base = self._options.path
        path = "/" if request.path == base else request.path.removeprefix(base)

        if path == request.path or not path.startswith("/"):
            return _not_found(request)

        if path.startswith("/static/"):
            name = path.removeprefix("/static/")
            if request.method not in _READ:
                return _not_allowed(request, ["GET"])

            return self._static(request, name)

        return self._dispatch(request, path)

    def _dispatch(self, request: PanelRequest, path: str) -> PanelResponse:
        """Answer with the route of ``path`` and the request's method, behind its guard.

        404 when no route has the path; 405 when none of those that have it
        takes the method (HEAD is answered as GET), as the router answers.
        """
        routes = [route for route in ROUTES if route.match(path) is not None]

        if not routes:
            return _not_found(request)

        method = "GET" if request.method == "HEAD" else request.method

        for route in routes:
            if route.method == method:
                return self._guarded(route, request)

        return _not_allowed(request, [route.method for route in routes])

    def _guarded(self, route: PanelRoute, request: PanelRequest) -> PanelResponse:
        """The route's handler, behind what ``x-shieldon-auth`` asks.

        ``PanelRoute`` refuses a route that needs any other guard, until the
        guard is here.
        """
        handler = self._handlers[route.handler]

        if route.auth == "guest":
            return self._with_session(request, handler)

        return self._signed_in(request, handler)

    def _with_session(self, request: PanelRequest, answer: _Signed) -> PanelResponse:
        """Answer with the request's session, opening one if it has none, and keep it."""
        session_id = request.cookie(self._options.cookie_name)
        session = self._sessions.read(session_id)

        if session_id is None or session is None:
            session_id, session = self._sessions.start()

        actor, session = self._auth.actor(session)
        response = answer(request, session, actor)
        self._sessions.save(session_id, session)

        return response.with_headers(("Set-Cookie", self._cookie(session_id)))

    def _signed_in(self, request: PanelRequest, answer: _Signed) -> PanelResponse:
        """Answer someone signed in; a guest goes to the login page, or gets 401 JSON."""

        def guarded(
            request: PanelRequest, session: PanelSession, actor: PanelActor | None
        ) -> PanelResponse:
            if actor is not None:
                return answer(request, session, actor)

            if request.expects_json():
                return PanelResponse.json(
                    401, {"message": "Unauthenticated.", "reason": "unauthenticated"}
                )

            return PanelResponse.redirect(f"{self._options.path}/login")

        return self._with_session(request, guarded)

    def _shell(
        self, request: PanelRequest, session: PanelSession, actor: PanelActor | None
    ) -> PanelResponse:
        options = self._options
        bootstrap: ShellBootstrap = {
            "basePath": options.path,
            "apiPath": f"{options.path}/api",
            "csrfToken": session.csrf_token,
            "locale": options.locale.value,
            "appName": options.app_name if options.app_name.strip() else "Shieldon",
            "logo": PanelLogo.default_state() if actor is None else self._logo.state(),
            "auth": "shieldon",
        }
        page = Shell.render(
            options.locale,
            f"{options.path}/static",
            self._assets.script(),
            self._assets.styles(),
            bootstrap,
        )

        return PanelResponse.html(200, page).with_headers(
            ("Cache-Control", "no-store, private"),
            ("X-Robots-Tag", "noindex, nofollow"),
        )

    def _show_logo(
        self, request: PanelRequest, session: PanelSession, actor: PanelActor | None
    ) -> PanelResponse:
        """The uploaded logo, cached for good when the URL names its current version."""
        logo = self._options.logo.get()

        if logo is None:
            return _not_found(request)

        cache = (
            "private, max-age=31536000, immutable"
            if request.query.get("v") == logo.version()
            else "private, no-cache"
        )

        return PanelResponse(
            200,
            (
                ("Content-Type", logo.mime_type()),
                ("Content-Disposition", f'inline; filename="logo.{logo.format.value}"'),
                ("X-Content-Type-Options", "nosniff"),
                ("Content-Security-Policy", LOGO_CSP),
                ("Cache-Control", cache),
            ),
            logo.bytes,
        )

    def _static(self, request: PanelRequest, name: str) -> PanelResponse:
        asset = self._assets.get(name)

        if asset is None:
            return _not_found(request)

        return PanelResponse(
            200,
            (
                ("Content-Type", asset.content_type),
                ("Cache-Control", asset.cache_control),
                ("X-Content-Type-Options", "nosniff"),
            ),
            asset.body,
        )

    def _cookie(self, session_id: str) -> str:
        options = self._options
        secure = "; Secure" if options.secure_cookie else ""

        return (
            f"{options.cookie_name}={session_id}; Path={options.path}; "
            f"Max-Age={Sessions.LIFETIME}; HttpOnly; SameSite=Lax{secure}"
        )


def _not_found(request: PanelRequest) -> PanelResponse:
    if request.expects_json():
        return PanelResponse.json(404, {"message": ""})

    return PanelResponse.html(404, _NOT_FOUND_PAGE)


def _not_allowed(request: PanelRequest, methods: list[str]) -> PanelResponse:
    """405, naming the methods the path takes: HEAD beside GET, as the router answers."""
    allowed = ", ".join(
        dict.fromkeys(
            name
            for method in methods
            for name in ([method, "HEAD"] if method == "GET" else [method])
        )
    )

    if request.expects_json():
        response = PanelResponse.json(
            405,
            {
                "message": f"The {request.method} method is not supported for this route. "
                f"Supported methods: {allowed}."
            },
        )
    else:
        response = PanelResponse.html(405, _NOT_ALLOWED_PAGE)

    return response.with_headers(("Allow", allowed))
