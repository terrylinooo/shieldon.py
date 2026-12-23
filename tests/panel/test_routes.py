"""The route table against the contract's operations (PHP: PanelContractTest)."""

import json
import re
from typing import Any

import pytest
from tests.fakes.panels import CONTRACT, make_panel

from shieldon.panel.request import PanelRequest
from shieldon.panel.routes import PAGES, ROUTES, PanelRoute, Throttle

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
        assert route.permission == operation["x-shieldon-permission"]
        assert route.sudo is operation["x-shieldon-sudo"]
        assert route.state_changing is operation["x-shieldon-state-changing"]
        assert route.throttle == (None if throttle is None else Throttle(**throttle))


def test_every_operation_outside_the_api_has_a_route() -> None:
    routed = {route.operation_id for route in ROUTES}
    pages = {
        operation_id
        for operation_id, (_, path, _) in operations().items()
        if not path.startswith("/api/")
    }

    # Stage P1a serves the pages and the logo; the API comes in P1b.
    assert routed == pages == {"getLoginPage", "getLogo", "getShellHome", "getShellPage"}
    assert len({(route.method, route.path) for route in ROUTES}) == len(ROUTES)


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


@pytest.mark.parametrize(
    ("changes", "needs"),
    [
        ({"state_changing": True}, "CSRF (state-changing)"),
        ({"permission": "rules:write"}, "a permission"),
        ({"sudo": True}, "sudo mode"),
        ({"throttle": Throttle(limit=6, minutes=1, bucket="b")}, "a rate limit"),
        ({"auth": "setup"}, "the setup state"),
    ],
)
def test_refuses_a_route_whose_guard_is_not_there(changes: dict[str, Any], needs: str) -> None:
    with pytest.raises(ValueError, match=rf"^x needs {re.escape(needs)}, which no guard"):
        PanelRoute(
            **{
                "method": "POST",
                "path": "/api/x",
                "operation_id": "x",
                "handler": "shell",
                "auth": "signed_in",
                **changes,
            }
        )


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

    assert deleted.status == 200
