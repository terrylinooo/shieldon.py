"""The route table against the contract's operations (PHP: PanelContractTest)."""

import json
from typing import Any

import pytest
from tests.fakes.panel_cases import SERVED
from tests.fakes.panels import CONTRACT, make_panel

from shieldon.panel.request import PanelRequest
from shieldon.panel.routes import PAGES, ROUTES, PanelRoute, Throttle, _route

OPENAPI: dict[str, Any] = json.loads((CONTRACT / "openapi.json").read_text(encoding="utf-8"))
METHODS = ("get", "put", "post", "delete", "patch")


def operations() -> dict[str, tuple[str, str, dict[str, Any]]]:
    return {
        operation["operationId"]: (method.upper(), path, operation)
        for path, item in OPENAPI["paths"].items()
        for method, operation in item.items()
        if method in METHODS
    }


def test_every_route_is_a_contract_operation_with_its_fields() -> None:
    contract = operations()

    for route in ROUTES:
        assert route.operation_id in contract, f"{route.operation_id} is not in the contract"

        method, path, operation = contract[route.operation_id]
        throttle = operation["x-shieldon-throttle"]

        assert (route.method, route.path) == (method, path)
        assert route.auth == operation["x-shieldon-auth"]
        permission = operation["x-shieldon-permission"]
        assert route.permission == (
            tuple(permission) if isinstance(permission, list) else permission
        )
        assert route.sudo is operation["x-shieldon-sudo"]
        assert route.state_changing is operation["x-shieldon-state-changing"]
        assert route.throttle == (None if throttle is None else Throttle(**throttle))


# The operations that come with the REST API and the MCP server, a later
# stage: the API keys, the REST API's docs and the approvals.
LATER = frozenset(
    {
        "listApiKeys",
        "createApiKey",
        "revokeApiKey",
        "getApiDocs",
        "getRestOpenApi",
        "listApprovals",
        "approveApproval",
        "rejectApproval",
    }
)


def test_every_operation_but_the_rest_api_s_and_the_approvals_has_a_route() -> None:
    routed = {route.operation_id for route in ROUTES}

    # Stage P1a served the pages and the logo, P1b signing in and the
    # account, P2a and P2b the read-only pages, P3 every change the pages
    # make: the rules, the settings, the logo, the users, the edge, the
    # pipeline and the components.
    assert routed == set(operations()) - LATER == SERVED
    assert len({(route.method, route.path) for route in ROUTES}) == len(ROUTES)
    # The catch-all last, so that it never takes another route's path.
    assert ROUTES[-1].operation_id == "getShellPage"


def test_a_fixed_path_comes_before_the_parameter_that_would_take_it() -> None:
    def first(method: str, path: str) -> str:
        return next(
            r.operation_id for r in ROUTES if r.method == method and r.match(path) is not None
        )

    assert first("PUT", "/api/components/pipeline") == "arrangePipeline"
    assert first("DELETE", "/api/components/pipeline") == "resetPipeline"
    assert first("PUT", "/api/components/7") == "updateComponent"
    assert first("PUT", "/api/users/two-factor-policy") == "updateTwoFactorPolicy"
    assert first("PUT", "/api/users/7") == "updateUser"


def test_matches_each_path_parameter_as_the_contract_s_pattern_says() -> None:
    _, _, operation = operations()["getShellPage"]
    (page,) = operation["parameters"]

    assert page["schema"]["pattern"] == f"^({PAGES.pattern})$"

    route = next(route for route in ROUTES if route.operation_id == "getShellPage")

    assert route.match("/edge/ranges/cloudflare") == {"page": "edge/ranges/cloudflare"}
    assert route.match("/edge/ranges/Cloudflare") is None
    assert route.match("/nowhere") is None


def test_matches_a_segment_when_a_parameter_has_no_pattern() -> None:
    route = PanelRoute(
        method="GET", path="/api/users/{user}", operation_id="x", handler="shell", auth="guest"
    )

    assert route.match("/api/users/7") == {"user": "7"}
    assert route.match("/api/users/7/x") is None
    assert route.match("/api/users.7") is None


def test_lists_the_permissions_a_route_needs() -> None:
    def route(permission: str | tuple[str, ...] | None) -> PanelRoute:
        return PanelRoute(
            method="GET",
            path="/x",
            operation_id="x",
            handler="shell",
            auth="signed_in",
            permission=permission,
        )

    assert route(None).permissions() == ()
    assert route("rules:view").permissions() == ("rules:view",)
    assert route(("system:view", "edge:test")).permissions() == ("system:view", "edge:test")


def test_a_row_takes_its_permission_and_whether_it_changes_state() -> None:
    plain = _route("POST", "/api/x", "x", "session", "signed_in")
    check = _route(
        "POST",
        "/api/x/test",
        "testX",
        "session",
        "signed_in",
        permission=("system:view", "edge:test"),
        state_changing=False,
    )

    assert plain.state_changing
    assert not _route("GET", "/api/x", "x", "session", "signed_in").state_changing
    assert plain.permissions() == ()
    assert check.permissions() == ("system:view", "edge:test")
    assert not check.state_changing


def test_a_route_naming_a_handler_the_panel_lacks_fails_at_construction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    typo = _route("GET", "/api/x", "x", "sesion", "guest")
    monkeypatch.setattr("shieldon.panel.panel.ROUTES", (typo, *ROUTES))

    with pytest.raises(RuntimeError, match="handlers the panel does not have: sesion"):
        make_panel()


def test_names_every_method_of_a_path_when_refusing_another(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    routes = (
        PanelRoute(method="GET", path="/login", operation_id="a", handler="shell", auth="guest"),
        PanelRoute(method="DELETE", path="/login", operation_id="b", handler="shell", auth="guest"),
    )
    monkeypatch.setattr("shieldon.panel.panel.ROUTES", routes)
    panel, _ = make_panel()

    answer = panel.handle(
        PanelRequest(method="PUT", path="/shieldon/login", headers={"accept": "application/json"})
    )

    assert (answer.status, answer.header("allow")) == (405, "GET, HEAD, DELETE")
    assert json.loads(answer.body)["message"] == (
        "The PUT method is not supported for this route. Supported methods: GET, HEAD, DELETE."
    )

    deleted = panel.handle(PanelRequest(method="DELETE", path="/shieldon/login"))

    # Routed, and refused for want of a CSRF token.
    assert deleted.status == 419
