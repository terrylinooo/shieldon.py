"""The panel's routes: one row per contract operation, matched and guarded in one place."""

import re
from dataclasses import dataclass, field
from typing import Final, Literal, final

# Who may call an operation: the contract's x-shieldon-auth.
type RouteAuth = Literal["guest", "setup", "signed_in"]

# The SPA's pages (the contract's getShellPage pattern); React Router takes over in the browser.
PAGES: Final = re.compile(
    r"rules|logs|components|components/about|edge|edge/[a-z]+|edge/blocklist/[a-z]+"
    r"|edge/ranges/[a-z]+|settings|system|users|api-keys|api-docs|api-docs/mcp|approvals"
    r"|audit|account"
)
_PARAMETER: Final = re.compile(r"\{([A-Za-z]+)\}")


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class Throttle:
    """A route's rate limit (the contract's x-shieldon-throttle): ``limit`` a ``minutes``."""

    limit: int
    minutes: int
    bucket: str


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class PanelRoute:
    """One contract operation: how it is matched, who may call it, which handler answers.

    The fields after ``handler`` are the operation's ``x-shieldon-*``
    fields, as ``contracts/panel/openapi.json`` gives them (a list of
    permissions, all needed, is a tuple); ``tests/panel/test_routes.py``
    holds the two to each other. ``path`` is the contract's path, under
    the panel's; each ``{name}`` in it matches ``parameters[name]`` (a
    pattern), or one segment when not given.

    ``Panel`` guards every route alike before its handler, in this order:
    the CSRF token (every method but GET and HEAD), ``auth``, each
    ``permission``, ``sudo`` mode, then the ``throttle``. A later stage
    adds an operation as one more row and its handler.
    """

    method: str
    path: str
    operation_id: str
    handler: str
    auth: RouteAuth
    permission: str | tuple[str, ...] | None = None
    sudo: bool = False
    state_changing: bool = False
    throttle: Throttle | None = None
    parameters: dict[str, re.Pattern[str]] = field(default_factory=dict)
    pattern: re.Pattern[str] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "pattern", _compile(self.path, self.parameters))

    def permissions(self) -> tuple[str, ...]:
        """The permissions needed, all of them."""
        if self.permission is None:
            return ()

        return (self.permission,) if isinstance(self.permission, str) else self.permission

    def match(self, path: str) -> dict[str, str] | None:
        """The path's parameters when ``path`` (under the panel's) is this route's."""
        found = self.pattern.fullmatch(path)

        return None if found is None else found.groupdict()


def _compile(path: str, parameters: dict[str, re.Pattern[str]]) -> re.Pattern[str]:
    parts: list[str] = []
    last = 0

    for found in _PARAMETER.finditer(path):
        parts.append(re.escape(path[last : found.start()]))
        name = found[1]
        inner = parameters[name].pattern if name in parameters else "[^/]+"
        parts.append(f"(?P<{name}>{inner})")
        last = found.end()

    parts.append(re.escape(path[last:]))

    return re.compile("".join(parts))


def _route(
    method: str,
    path: str,
    operation_id: str,
    handler: str,
    auth: RouteAuth,
    *,
    permission: str | tuple[str, ...] | None = None,
    sudo: bool = False,
    state_changing: bool | None = None,
    throttle: Throttle | None = None,
    parameters: dict[str, re.Pattern[str]] | None = None,
) -> PanelRoute:
    """A row. ``state_changing``, when not given, is whether the method is not GET.

    Give it for the contract's operations that are a POST but change
    nothing (a test or a check that is run, not saved).
    """
    return PanelRoute(
        method=method,
        path=path,
        operation_id=operation_id,
        handler=handler,
        auth=auth,
        permission=permission,
        sudo=sudo,
        state_changing=method != "GET" if state_changing is None else state_changing,
        throttle=throttle,
        parameters=parameters or {},
    )


# An address in a path, as the contract's getRule takes it.
_IP: Final = re.compile(r"[0-9A-Fa-f:.]{2,45}")
# An edge firewall driver, and an edge network the trusted-proxy presets read.
_EDGE: Final = re.compile(r"cloudflare|aws|google|azure")

# The operations served so far, by stage: P1a the pages and the logo, P1b
# signing in and the account, P2a and P2b the read-only pages. Each later
# one is a row here, with its handler.
ROUTES: Final = (
    _route("GET", "/login", "getLoginPage", "shell", "guest"),
    _route("GET", "/api/auth/session", "getSession", "session", "guest"),
    _route("POST", "/api/auth/login", "login", "login", "guest"),
    _route("POST", "/api/auth/two-factor", "verifyTwoFactor", "verify_two_factor", "guest"),
    _route("POST", "/api/auth/logout", "logout", "logout", "guest"),
    _route(
        "POST",
        "/api/auth/confirm",
        "confirmPassword",
        "confirm_password",
        "setup",
        throttle=Throttle(limit=20, minutes=1, bucket="confirm"),
    ),
    _route("GET", "/api/account", "getAccount", "account", "setup"),
    _route(
        "POST", "/api/account/two-factor", "beginTwoFactor", "begin_two_factor", "setup", sudo=True
    ),
    _route(
        "POST", "/api/account/two-factor/confirm", "confirmTwoFactor", "confirm_two_factor", "setup"
    ),
    _route(
        "PUT",
        "/api/account/password",
        "changePassword",
        "change_password",
        "signed_in",
        throttle=Throttle(limit=10, minutes=1, bucket="account"),
    ),
    _route(
        "POST",
        "/api/account/two-factor/recovery-codes",
        "regenerateRecoveryCodes",
        "regenerate_recovery_codes",
        "signed_in",
        sudo=True,
    ),
    _route(
        "DELETE",
        "/api/account/two-factor",
        "disableTwoFactor",
        "disable_two_factor",
        "signed_in",
        sudo=True,
    ),
    _route(
        "GET",
        "/api/dashboard",
        "getDashboard",
        "dashboard",
        "signed_in",
        permission="dashboard:view",
    ),
    _route("GET", "/api/edge", "getEdge", "edge", "signed_in", permission="edge:view"),
    _route("GET", "/api/rules", "listRules", "rules", "signed_in", permission="rules:view"),
    _route(
        "GET",
        "/api/rules/{ip}",
        "getRule",
        "rule",
        "signed_in",
        permission="rules:view",
        parameters={"ip": _IP},
    ),
    _route("GET", "/api/logs", "listLogs", "logs", "signed_in", permission="logs:view"),
    _route("GET", "/api/audit", "listAudit", "audit", "signed_in", permission="audit:view"),
    _route("GET", "/api/users", "listUsers", "users", "signed_in", permission="users:view"),
    _route(
        "GET", "/api/settings", "getSettings", "settings", "signed_in", permission="settings:view"
    ),
    _route("GET", "/api/system", "getSystem", "system", "signed_in", permission="system:view"),
    _route(
        "POST",
        "/api/system/network-checks",
        "runNetworkChecks",
        "network_checks",
        "signed_in",
        permission=("system:view", "edge:test"),
        state_changing=False,
        throttle=Throttle(limit=3, minutes=1, bucket="system-network"),
    ),
    _route(
        "POST",
        "/api/edge/test/{provider}",
        "testEdgeProvider",
        "test_edge_provider",
        "signed_in",
        permission="edge:test",
        state_changing=False,
        throttle=Throttle(limit=10, minutes=1, bucket="edge-test"),
        parameters={"provider": _EDGE},
    ),
    _route(
        "GET",
        "/api/edge/blocklist/{provider}",
        "getEdgeBlocklist",
        "edge_blocklist",
        "signed_in",
        permission="edge:view",
        parameters={"provider": _EDGE},
    ),
    _route(
        "GET",
        "/api/edge/ranges",
        "listEdgeRanges",
        "edge_ranges_list",
        "signed_in",
        permission="edge:view",
    ),
    _route(
        "GET",
        "/api/edge/ranges/{edge}",
        "getEdgeRanges",
        "edge_ranges",
        "signed_in",
        permission="edge:view",
        parameters={"edge": _EDGE},
    ),
    _route(
        "GET",
        "/api/edge/ranges/{edge}/check",
        "checkEdgeRange",
        "check_edge_range",
        "signed_in",
        permission="edge:view",
        parameters={"edge": _EDGE},
    ),
    _route(
        "GET",
        "/api/components",
        "getPipeline",
        "pipeline",
        "signed_in",
        permission="components:view",
    ),
    _route(
        "POST",
        "/api/components/pipeline/check",
        "checkPipeline",
        "check_pipeline",
        "signed_in",
        permission="components:view",
        state_changing=False,
        throttle=Throttle(limit=120, minutes=1, bucket="components-check"),
    ),
    _route(
        "POST",
        "/api/components/trial",
        "trialPipeline",
        "trial_pipeline",
        "signed_in",
        permission="components:view",
        state_changing=False,
        throttle=Throttle(limit=60, minutes=1, bucket="components-trial"),
    ),
    _route(
        "GET",
        "/api/components/probes",
        "getProbes",
        "probes",
        "signed_in",
        permission="components:view",
    ),
    _route(
        "POST",
        "/api/components/probes/test",
        "testProbe",
        "test_probe",
        "signed_in",
        permission="components:view",
        state_changing=False,
        throttle=Throttle(limit=60, minutes=1, bucket="components-probes"),
    ),
    _route("GET", "/logo", "getLogo", "logo", "signed_in"),
    _route("GET", "/", "getShellHome", "shell", "signed_in"),
    # The catch-all last, after every other route.
    _route("GET", "/{page}", "getShellPage", "shell", "signed_in", parameters={"page": PAGES}),
)
