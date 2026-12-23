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
    fields, as ``contracts/panel/openapi.json`` gives them;
    ``tests/panel/test_routes.py`` holds the two to each other. ``path`` is
    the contract's path, under the panel's; each ``{name}`` in it matches
    ``parameters[name]`` (a pattern), or one segment when not given.

    A route that needs what the dispatcher does not enforce yet (CSRF,
    a permission, sudo mode, a rate limit, the ``setup`` state) is refused
    when it is made, so no route is ever served without its guard.
    """

    method: str
    path: str
    operation_id: str
    handler: str
    auth: RouteAuth
    permission: str | None = None
    sudo: bool = False
    state_changing: bool = False
    throttle: Throttle | None = None
    parameters: dict[str, re.Pattern[str]] = field(default_factory=dict)
    pattern: re.Pattern[str] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        unguarded = [
            name
            for name, needed in (
                ("CSRF (state-changing)", self.state_changing),
                ("a permission", self.permission is not None),
                ("sudo mode", self.sudo),
                ("a rate limit", self.throttle is not None),
                ("the setup state", self.auth == "setup"),
            )
            if needed
        ]

        if unguarded:
            msg = f"{self.operation_id} needs {', '.join(unguarded)}, which no guard enforces yet."
            raise ValueError(msg)

        object.__setattr__(self, "pattern", _compile(self.path, self.parameters))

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


# Stage P1a's operations. Each later one is a row here, with its handler.
ROUTES: Final = (
    PanelRoute(
        method="GET", path="/login", operation_id="getLoginPage", handler="shell", auth="guest"
    ),
    PanelRoute(
        method="GET", path="/logo", operation_id="getLogo", handler="logo", auth="signed_in"
    ),
    PanelRoute(
        method="GET", path="/", operation_id="getShellHome", handler="shell", auth="signed_in"
    ),
    PanelRoute(
        method="GET",
        path="/{page}",
        operation_id="getShellPage",
        handler="shell",
        auth="signed_in",
        parameters={"page": PAGES},
    ),
)
