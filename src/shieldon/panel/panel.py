"""The admin panel: its pages, its logo and its built files, for any server."""

import hmac
from collections.abc import Callable, Mapping
from typing import Final, final

from shieldon.dns.system_resolver import SystemResolver
from shieldon.edge.urllib_edge_http import UrllibEdgeHttp
from shieldon.panel.accounts.accounts import Accounts
from shieldon.panel.api import answers
from shieldon.panel.api.account_api import AccountApi
from shieldon.panel.api.auth_api import AuthApi
from shieldon.panel.api.components_api import ComponentsApi
from shieldon.panel.api.edge_api import EdgeApi
from shieldon.panel.api.firewall_api import FirewallApi
from shieldon.panel.api.logo_api import LogoApi
from shieldon.panel.api.panel_api import PanelApi
from shieldon.panel.api.rules_api import RulesApi
from shieldon.panel.api.users_api import UsersApi
from shieldon.panel.api.validation import Invalid
from shieldon.panel.assets import PanelAssets
from shieldon.panel.audit.auditor import Auditor
from shieldon.panel.auth.login_throttle import LoginThrottle
from shieldon.panel.auth.panel_auth import PanelAuth
from shieldon.panel.auth.panel_secret_box import PanelSecretBox
from shieldon.panel.auth.two_factor import TwoFactor
from shieldon.panel.auth.two_factor_policy import TwoFactorPolicy
from shieldon.panel.call import PanelCall
from shieldon.panel.firewall.edge_blocklist_view import EdgeBlocklistView
from shieldon.panel.firewall.edge_setup import EdgeSetup
from shieldon.panel.firewall.edge_status import EdgeStatus
from shieldon.panel.firewall.edge_syncs import EdgeSyncs
from shieldon.panel.firewall.panel_firewall import PanelFirewall
from shieldon.panel.firewall.settings_check import CAPTCHA_DRIVERS
from shieldon.panel.limits.rate_limiter import RateLimiter
from shieldon.panel.logo.panel_logo import PanelLogo
from shieldon.panel.options import PanelOptions
from shieldon.panel.request import PanelRequest
from shieldon.panel.response import PanelResponse
from shieldon.panel.routes import ROUTES, PanelRoute, Throttle
from shieldon.panel.sessions.sessions import Sessions
from shieldon.panel.shell import Shell, ShellBootstrap
from shieldon.panel.system.doctor import Doctor
from shieldon.panel.system.system_report import SystemReport
from shieldon.pipeline.pipeline_catalog import PipelineCatalog
from shieldon.pipeline.running_pipeline import RunningPipeline
from shieldon.pipeline.stage_context import StageServices
from shieldon.settings.default_settings import DEFAULT_SETTINGS
from shieldon.settings.settings_loader import SettingsLoader, layered
from shieldon.storage.in_memory_component_repository import InMemoryComponentRepository
from shieldon.storage.in_memory_counter_store import InMemoryCounterStore
from shieldon.storage.in_memory_edge_state_repository import InMemoryEdgeStateRepository
from shieldon.storage.in_memory_log_repository import InMemoryLogRepository
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository
from shieldon.storage.in_memory_settings_repository import InMemorySettingsRepository

_READ: Final = frozenset({"GET", "HEAD"})
# The methods that need no CSRF token (Laravel's VerifyCsrfToken).
_SAFE: Final = frozenset({"GET", "HEAD", "OPTIONS"})
# Served logos run nothing: an SVG opened at its address directly is
# sandboxed and may load nothing, and nosniff keeps any logo from being read
# as another type.
LOGO_CSP: Final = "default-src 'none'; style-src 'unsafe-inline'; sandbox"
_NOT_FOUND_PAGE: Final = (
    '<!DOCTYPE html>\n<html lang="en">\n<head><meta charset="utf-8"><title>Not Found</title>'
    "</head>\n<body><h1>404 Not Found</h1></body>\n</html>\n"
)
_EXPIRED_PAGE: Final = (
    '<!DOCTYPE html>\n<html lang="en">\n<head><meta charset="utf-8"><title>Page Expired</title>'
    "</head>\n<body><h1>419 Page Expired</h1></body>\n</html>\n"
)
_NOT_ALLOWED_PAGE: Final = (
    '<!DOCTYPE html>\n<html lang="en">\n<head><meta charset="utf-8">'
    "<title>Method Not Allowed</title></head>\n<body><h1>405 Method Not Allowed</h1></body>\n"
    "</html>\n"
)

type _Handler = Callable[[PanelCall], PanelResponse]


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
    - ``/api/auth/...`` and ``/api/account...``: signing in and out, sudo
      mode, and the account's own password and second factor (JSON);
    - ``GET /static/...``: the built frontend, for anyone.

    ``HEAD`` is answered as ``GET``. Every answer carries
    ``X-Frame-Options: DENY`` and ``Content-Security-Policy:
    frame-ancestors 'none'``: the panel is never framed. Every route opens
    a session (a cookie with an opaque id; see ``Sessions``), and every
    method but GET and HEAD needs the session's CSRF token in
    ``X-CSRF-TOKEN``.
    """

    __slots__ = (
        "_accounts",
        "_assets",
        "_auth",
        "_firewall",
        "_handlers",
        "_limiter",
        "_logo",
        "_options",
        "_sessions",
        "_two_factor",
    )

    # The largest body taken (a logo of 256 KB, multipart, fits); the ASGI
    # and WSGI apps read no more than one byte past it.
    MAX_BODY: Final = 1_048_576

    def __init__(self, options: PanelOptions, assets: PanelAssets | None = None) -> None:
        clock = options.clock
        self._options = options
        self._assets = assets or PanelAssets()
        self._accounts = Accounts(options.accounts, options.hasher, clock)
        self._sessions = Sessions(options.sessions, options.secret_key, clock)
        policy = TwoFactorPolicy(options.two_factor_policy)
        self._auth = PanelAuth(self._accounts, policy, clock, options.session_minutes)
        self._two_factor = TwoFactor(
            options.accounts, PanelSecretBox(options.secret_key), clock, _issuer(options.app_name)
        )
        self._limiter = RateLimiter(options.limits, clock)
        self._logo = PanelLogo(options.logo, options.path, options.logo_url)
        throttle = LoginThrottle(self._limiter)
        auditor = Auditor(options.audit, clock)
        auth = AuthApi(self._accounts, self._auth, self._two_factor, throttle, auditor)
        account = AccountApi(
            self._accounts, self._auth, self._two_factor, policy, throttle, auditor
        )
        self._firewall = firewall = _firewall(options)
        doctor = Doctor(
            firewall,
            self._accounts,
            options.audit,
            self._assets,
            options.system,
            options.session_minutes,
        )
        report = SystemReport(
            firewall,
            doctor,
            options.system,
            options.two_factor_policy,
            options.path,
            options.session_minutes,
        )
        syncs = EdgeSyncs.of(firewall, clock, options.events)
        pages = FirewallApi(firewall, clock)
        rules = RulesApi(firewall, clock, auditor, syncs)
        panel = PanelApi(
            firewall, self._accounts, policy, options.audit, report, self._auth, auditor, syncs
        )
        edges = EdgeApi(
            firewall,
            EdgeBlocklistView(firewall.edge_status, firewall.edge_state, firewall.rules, clock),
            clock,
            auditor,
            syncs,
        )
        pipeline = ComponentsApi(firewall, clock, self._auth, auditor)
        logo = LogoApi(options.logo, self._logo, clock, auditor)
        users = UsersApi(self._accounts, self._two_factor, policy, clock, auditor)
        # The handlers the routes name.
        self._handlers: Mapping[str, _Handler] = {
            "shell": self._shell,
            "logo": self._show_logo,
            "upload_logo": logo.upload,
            "delete_logo": logo.delete,
            "session": auth.session,
            "login": auth.login,
            "verify_two_factor": auth.verify_two_factor,
            "logout": auth.logout,
            "confirm_password": auth.confirm_password,
            "account": account.show,
            "change_password": account.change_password,
            "begin_two_factor": account.begin_two_factor,
            "confirm_two_factor": account.confirm_two_factor,
            "regenerate_recovery_codes": account.regenerate_recovery_codes,
            "disable_two_factor": account.disable_two_factor,
            "dashboard": pages.dashboard,
            "edge": pages.edge,
            "rules": pages.rules,
            "rule": pages.rule,
            "create_rule": rules.create,
            "update_rule": rules.update,
            "delete_rule": rules.delete,
            "logs": pages.logs,
            "audit": panel.audit,
            "users": panel.users,
            "create_user": users.create,
            "update_user": users.update,
            "delete_user": users.delete,
            "set_user_password": users.set_password,
            "reset_user_two_factor": users.reset_two_factor,
            "update_two_factor_policy": users.update_policy,
            "settings": panel.settings,
            "update_settings": panel.update_settings,
            "system": panel.system,
            "network_checks": panel.network_checks,
            "test_edge_provider": edges.test_provider,
            "sync_edge": edges.sync,
            "add_to_edge_blocklist": edges.add_to_blocklist,
            "remove_from_edge_blocklist": edges.remove_from_blocklist,
            "edge_blocklist": edges.blocklist,
            "edge_ranges_list": edges.ranges,
            "edge_ranges": edges.edge_ranges,
            "check_edge_range": edges.check_range,
            "add_edge_ranges": edges.add_ranges,
            "remove_edge_ranges": edges.remove_ranges,
            "reset_edge_ranges": edges.reset_ranges,
            "refresh_edge_ranges": edges.refresh_ranges,
            "pipeline": pipeline.pipeline,
            "check_pipeline": pipeline.check,
            "trial_pipeline": pipeline.trial,
            "probes": pipeline.probes,
            "test_probe": pipeline.test_probe,
            "arrange_pipeline": pipeline.arrange,
            "reset_pipeline": pipeline.reset,
            "create_component": pipeline.create,
            "update_component": pipeline.update,
            "delete_component": pipeline.delete,
        }
        unknown = sorted({route.handler for route in ROUTES} - self._handlers.keys())

        if unknown:
            msg = f"Routes name handlers the panel does not have: {', '.join(unknown)}."
            raise RuntimeError(msg)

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

    @property
    def two_factor(self) -> TwoFactor:
        return self._two_factor

    @property
    def firewall(self) -> PanelFirewall:
        """The firewall's stores and setup the pages read: those given, or in memory."""
        return self._firewall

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
        routes = [(route, found) for route in ROUTES if (found := route.match(path)) is not None]

        if not routes:
            return _not_found(request)

        method = "GET" if request.method == "HEAD" else request.method

        for route, params in routes:
            if route.method == method:
                return self._with_session(route, request, params)

        return _not_allowed(request, [route.method for route, _ in routes])

    def _with_session(
        self, route: PanelRoute, request: PanelRequest, params: dict[str, str]
    ) -> PanelResponse:
        """Answer with the request's session, opening one if it has none, and keep it.

        A handler that set ``renew`` has the session kept under a new id.
        """
        session_id = request.cookie(self._options.cookie_name)
        session = self._sessions.read(session_id)

        if session_id is None or session is None:
            session_id, session = self._sessions.start()

        actor, session = self._auth.actor(session)
        call = PanelCall(request, session, actor, params)
        response = self._guarded(route, call)

        if route.path.startswith("/api/") and response.header("cache-control") is None:
            # The API's answers carry the account's secrets (a TOTP secret,
            # recovery codes): no cache keeps them.
            response = response.with_headers(("Cache-Control", "no-store, private"))

        if call.renew:
            session_id = self._sessions.renew(session_id, call.session)
        else:
            self._sessions.save(session_id, call.session)

        return response.with_headers(("Set-Cookie", self._cookie(session_id)))

    def _guarded(self, route: PanelRoute, call: PanelCall) -> PanelResponse:
        """The route's handler behind its guards, in order (see ``PanelRoute``)."""
        request = call.request

        if request.method not in _SAFE and not _same(
            request.header("x-csrf-token") or "", call.session.csrf_token
        ):
            if request.expects_json():
                return PanelResponse.json(419, {"message": "CSRF token mismatch."})

            return PanelResponse.html(419, _EXPIRED_PAGE)

        refused = self._refused(route, call)

        if refused is not None:
            return refused

        if route.throttle is not None:
            return self._throttled(route.throttle, route, call)

        return self._answer(route, call)

    def _refused(self, route: PanelRoute, call: PanelCall) -> PanelResponse | None:
        """Who may not call the route: a guest, setup first, a permission, sudo mode."""
        if route.auth == "guest":
            return None

        actor = call.actor

        if actor is None:
            return self._guest(call.request)

        if (
            route.auth == "signed_in"
            and actor.must_set_up_two_factor
            and call.request.expects_json()
        ):
            return PanelResponse.json(
                403,
                {
                    "message": "Set up two-factor authentication first.",
                    "reason": "two_factor_setup",
                },
            )

        missing = next((need for need in route.permissions() if not actor.can(need)), None)

        if missing is not None:
            return answers.forbidden(missing)

        if route.sudo and not self._auth.confirmed(call.session):
            return answers.confirm()

        return None

    def _guest(self, request: PanelRequest) -> PanelResponse:
        """A guest where someone signed in is needed: the login page, or 401 JSON."""
        if request.expects_json():
            return PanelResponse.json(
                401, {"message": "Unauthenticated.", "reason": "unauthenticated"}
            )

        return PanelResponse.redirect(f"{self._options.path}/login")

    def _throttled(self, throttle: Throttle, route: PanelRoute, call: PanelCall) -> PanelResponse:
        """The route's rate limit, by client address, the bucket's routes counted together.

        Every request counts, those the handler then refuses included, and
        every answer says the limit and what is left of it.
        """
        key = f"panel-route:{throttle.bucket}:{call.ip}"
        limit = str(throttle.limit)

        if self._limiter.too_many(key, throttle.limit):
            wait = max(1, self._limiter.available_in(key))

            return PanelResponse.json(429, {"message": "Too Many Attempts."}).with_headers(
                ("Retry-After", str(wait)),
                ("X-RateLimit-Limit", limit),
                ("X-RateLimit-Remaining", "0"),
            )

        hits = self._limiter.hit(key, throttle.minutes * 60)

        return self._answer(route, call).with_headers(
            ("X-RateLimit-Limit", limit),
            ("X-RateLimit-Remaining", str(max(0, throttle.limit - hits))),
        )

    def _answer(self, route: PanelRoute, call: PanelCall) -> PanelResponse:
        try:
            return self._handlers[route.handler](call)
        except Invalid as error:
            return answers.invalid(error.errors)

    def _shell(self, call: PanelCall) -> PanelResponse:
        options, session, actor = self._options, call.session, call.actor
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

    def _show_logo(self, call: PanelCall) -> PanelResponse:
        """The uploaded logo, cached for good when the URL names its current version."""
        request = call.request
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


def _firewall(options: PanelOptions) -> PanelFirewall:
    """The firewall's stores and setup from the options, each store in memory when not given.

    The pipeline is the firewall's (``PanelOptions.pipeline``), whose
    settings and components the pages then read; without one, the panel
    arranges ``PanelOptions.stages`` on its own stores the same way.
    """
    clock = options.clock
    box = (
        options.secret_box if options.secret_box is not None else PanelSecretBox(options.secret_key)
    )
    edge = EdgeSetup(options.edge_http if options.edge_http is not None else UrllibEdgeHttp(), box)
    state = options.edge_state if options.edge_state is not None else InMemoryEdgeStateRepository()
    rules = options.rules if options.rules is not None else InMemoryRuleRepository(clock)
    pipeline = options.pipeline

    if pipeline is None:
        components = (
            options.components if options.components is not None else InMemoryComponentRepository()
        )
        pipeline = RunningPipeline(
            PipelineCatalog(options.stages, components, options.factories),
            SettingsLoader(
                layered(DEFAULT_SETTINGS, options.static_settings),
                options.settings if options.settings is not None else InMemorySettingsRepository(),
                options.schema,
            ),
            StageServices(
                rules=rules,
                counters=InMemoryCounterStore(clock),
                clock=clock,
                resolver=SystemResolver(),
                routes=options.routes,
            ),
        )

    return PanelFirewall(
        rules=rules,
        logs=options.logs if options.logs is not None else InMemoryLogRepository(),
        settings=pipeline.settings,
        edge_state=state,
        edge=edge,
        edge_status=EdgeStatus(edge, state),
        edge_ranges=options.edge_ranges,
        components=pipeline.catalog.components,
        catalog=pipeline.catalog,
        pipeline=pipeline,
        secret_box=box,
        runs_firewall=options.pipeline is not None,
        trusted_edge=options.trusted_edge,
        captcha_drivers=(
            CAPTCHA_DRIVERS if options.captcha_drivers is None else options.captcha_drivers
        ),
    )


def _issuer(app_name: str) -> str:
    """The TOTP issuer authenticator apps show: Shieldon, and the site's name (as PHP)."""
    name = app_name.strip()

    return "Shieldon" if name in {"", "Shieldon"} else f"Shieldon ({name})"


def _same(given: str, token: str) -> bool:
    return hmac.compare_digest(given.encode("utf-8", "surrogateescape"), token.encode())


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
