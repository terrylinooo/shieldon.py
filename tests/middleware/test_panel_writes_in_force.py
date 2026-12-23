"""The panel's changes in force: sent to the panel over HTTP, checked on real requests.

Each test signs in to the panel the configuration builds (``Panel`` on
``Setup.panel_options()``, through the test ``Client``: the session
cookie, the CSRF token, the password), sends the change a page sends,
and then a visitor's request through the WSGI or ASGI middleware of the
firewall ``Setup.firewall()`` builds from the same stores. Nothing is
restarted between the change and the request.
"""

import json
from typing import Any

from tests.fakes.panel_cases import Client
from tests.middleware import test_asgi
from tests.middleware.test_pipeline_in_force import (
    BOT,
    blocked,
    panel_config,
    panel_of,
    request,
    setup_of,
    site,
)

from shieldon.config import Setup
from shieldon.middleware.asgi import AsgiMiddleware
from shieldon.middleware.guard import Guard


def send(signed: Client, method: str, path: str, body: Any = None) -> tuple[int, Any]:
    spec: dict[str, Any] = {"method": method, "path": path}

    if body is not None:
        spec["body"] = body

    response = signed.send(spec)

    return response.status, json.loads(response.body) if response.body else None


def pipeline(signed: Client) -> dict[str, Any]:
    status, state = send(signed, "GET", "/api/components")
    assert status == 200

    return state  # type: ignore[no-any-return]


def switch_off(signed: Client, stage: str) -> None:
    """What the Rule components page sends when one switch is flipped off."""
    state = pipeline(signed)
    order = [entry["id"] for entry in state["stages"]]
    disabled = [entry["id"] for entry in state["stages"] if not entry["enabled"]]
    status, answer = send(
        signed,
        "PUT",
        "/api/components/pipeline",
        {"order": order, "disabled": [*disabled, stage], "version": state["version"]},
    )
    assert status == 200, answer


def asgi_status(setup: Setup, ip: str, agent: str = BOT, path: str = "/shop") -> int:
    middleware = AsgiMiddleware(test_asgi.App(), Guard(setup.firewall()))
    scope = test_asgi.scope(ip, path=path, headers=[(b"user-agent", agent.encode())])

    return test_asgi.call(middleware, scope).status


def test_a_stage_switched_off_in_the_panel_lets_the_bot_through_and_reset_blocks_it() -> None:
    setup = setup_of(panel_config())
    middleware = site(setup)
    signed = panel_of(setup)
    assert blocked(request(middleware, "192.0.2.10", agent=BOT))

    switch_off(signed, "user_agent")
    assert request(middleware, "192.0.2.11", agent=BOT).status == "200 OK"
    assert asgi_status(setup, "192.0.2.12") == 200

    status, _ = send(
        signed, "DELETE", "/api/components/pipeline", {"version": pipeline(signed)["version"]}
    )
    assert status == 200
    assert blocked(request(middleware, "192.0.2.13", agent=BOT))
    assert asgi_status(setup, "192.0.2.14") == 403


def test_a_user_agent_list_saved_in_the_settings_is_in_force_and_use_config_value_undoes_it() -> (
    None
):
    setup = setup_of(panel_config())
    middleware = site(setup)
    signed = panel_of(setup)

    status, answer = send(
        signed, "PUT", "/api/settings", {"values": {"rules.user_agent.deny": []}, "forget": []}
    )
    assert status == 200, answer
    assert request(middleware, "192.0.2.20", agent=BOT).status == "200 OK"
    assert asgi_status(setup, "192.0.2.21") == 200

    status, answer = send(
        signed, "PUT", "/api/settings", {"values": {}, "forget": ["rules.user_agent.deny"]}
    )
    assert status == 200, answer
    assert blocked(request(middleware, "192.0.2.22", agent=BOT))
    assert asgi_status(setup, "192.0.2.23") == 403


def test_a_ban_made_on_the_rules_page_blocks_the_address_and_its_removal_lets_it_in() -> None:
    setup = setup_of(panel_config())
    middleware = site(setup)
    signed = panel_of(setup)
    assert request(middleware, "192.0.2.30").status == "200 OK"

    status, answer = send(signed, "POST", "/api/rules", {"ip": "192.0.2.30", "type": "deny"})
    assert status == 201, answer
    assert blocked(request(middleware, "192.0.2.30"))
    assert asgi_status(setup, "192.0.2.30", agent="") == 403

    status, answer = send(signed, "PUT", "/api/rules/192.0.2.30", {"type": "allow"})
    assert status == 200, answer
    assert request(middleware, "192.0.2.30", agent=BOT).status == "200 OK"

    status, _ = send(signed, "DELETE", "/api/rules/192.0.2.30")
    assert status == 204
    assert blocked(request(middleware, "192.0.2.30", agent=BOT))
    assert request(middleware, "192.0.2.30").status == "200 OK"


def test_a_component_made_in_the_panel_decides_once_switched_on_and_not_once_deleted() -> None:
    setup = setup_of(panel_config())
    middleware = site(setup)
    signed = panel_of(setup)
    component = {
        "name": "Old admin paths",
        "description": "",
        "match": "any",
        "action": "deny",
        "conditions": [{"field": "path", "operator": "prefix", "value": "/old-admin"}],
    }

    status, made = send(signed, "POST", "/api/components", component)
    assert status == 201, made
    # A new component starts switched off.
    assert request(middleware, "192.0.2.40", "/old-admin/x").status == "200 OK"

    state = pipeline(signed)
    stage = f"component:{made['data']['id']}"
    disabled = [e["id"] for e in state["stages"] if not e["enabled"] and e["id"] != stage]
    status, answer = send(
        signed,
        "PUT",
        "/api/components/pipeline",
        {
            "order": [e["id"] for e in state["stages"]],
            "disabled": disabled,
            "version": state["version"],
        },
    )
    assert status == 200, answer
    assert blocked(request(middleware, "192.0.2.41", "/old-admin/x"))
    assert asgi_status(setup, "192.0.2.42", agent="", path="/old-admin/x") == 403

    status, _ = send(signed, "DELETE", f"/api/components/{made['data']['id']}")
    assert status == 204
    assert request(middleware, "192.0.2.43", "/old-admin/x").status == "200 OK"


def test_the_change_is_refused_without_the_csrf_token_and_nothing_changes() -> None:
    setup = setup_of(panel_config())
    middleware = site(setup)
    signed = panel_of(setup)
    response = signed.send(
        {
            "method": "PUT",
            "path": "/api/settings",
            "csrf": False,
            "body": {"values": {"rules.user_agent.deny": []}, "forget": []},
        }
    )

    assert response.status == 419
    assert blocked(request(middleware, "192.0.2.50", agent=BOT))
