"""The read-only pages: what the cases leave out, the query's checks and the stores that fail."""

import json
from datetime import UTC, datetime
from typing import Any

import pytest
from tests.fakes.panels import make_panel, signed_in

from shieldon.access.permissions import Permissions
from shieldon.enums.role import Role
from shieldon.panel.api.query import Field, checked, paging
from shieldon.panel.api.validation import Invalid
from shieldon.panel.panel import Panel
from shieldon.panel.request import PanelRequest
from shieldon.storage.in_memory_edge_state_repository import InMemoryEdgeStateRepository
from shieldon.storage.in_memory_settings_repository import InMemorySettingsRepository

JSON = {"accept": "application/json", "x-requested-with": "XMLHttpRequest"}


class Unreadable:
    """A store whose table is not there."""

    def __getattr__(self, name: str) -> Any:
        def fail(*args: object, **kwargs: object) -> Any:
            raise OSError("no such table")

        return fail


class UnreadableSyncs:
    """An edge state whose syncs cannot be read, as a missing table."""

    def __init__(self) -> None:
        self._state = InMemoryEdgeStateRepository()

    def __getattr__(self, name: str) -> Any:
        return getattr(self._state, name)

    def syncs(self) -> Any:
        raise OSError("no such table")


def answer(panel: Panel, path: str, user: str = "ada", **query: str) -> tuple[int, Any]:
    cookie = signed_in(panel, user)
    headers = JSON | {"cookie": f"shieldon_session={cookie}"}
    response = panel.handle(PanelRequest("GET", path, query, headers, b"", "127.0.0.1"))

    return response.status, json.loads(response.body)


def test_checks_a_query_as_laravel_s_validator_does() -> None:
    fields = {
        "page": Field("integer", min=1, max=10),
        "name": Field("string", max=3),
        "kind": Field("choice", choices=["a", "b"]),
        "since": Field("date"),
    }

    assert checked({"page": " +7 ", "name": "abc", "kind": "a", "since": ""}, fields) == {
        "page": 7,
        "name": "abc",
        "kind": "a",
    }
    assert checked({"since": "2026-12-01"}, fields) == {"since": datetime(2026, 12, 1, tzinfo=UTC)}
    assert checked({"since": "2026-12-01T08:00:00+08:00"}, fields)["since"] == datetime(
        2026, 12, 1, 0, tzinfo=UTC
    )

    with pytest.raises(Invalid) as raised:
        checked({"page": "07", "name": "abcd", "kind": "c", "since": "tomorrow"}, fields)

    assert raised.value.errors == {
        "page": ["The page field must be an integer."],
        "name": ["The name field must not be greater than 3 characters."],
        "kind": ["The selected kind is invalid."],
        "since": ["The since field format is invalid."],
    }

    with pytest.raises(Invalid) as raised:
        checked({"page": "0", "since": "2026-02-30"}, fields)

    assert raised.value.errors == {
        "page": ["The page field must be at least 1."],
        "since": ["The since field must be a valid date."],
    }

    with pytest.raises(Invalid) as raised:
        checked({"page": "11"}, fields)

    assert raised.value.errors == {"page": ["The page field must not be greater than 10."]}

    with pytest.raises(Invalid):
        checked({"page": "9" * 30}, fields)


def test_takes_the_default_page_when_the_query_gives_none() -> None:
    assert paging({}) == (1, 25)
    assert paging({"page": 3, "per_page": 10}, 50) == (3, 10)


def test_gives_the_rule_of_one_address_only_when_its_type_matches() -> None:
    panel, _ = make_panel()

    status, body = answer(panel, "/shieldon/api/rules", ip="203.0.113.7", type="allow")

    assert status == 200
    assert body["data"] == []
    assert body["meta"] == {"total": 0, "page": 1, "per_page": 25, "last_page": 1}


def test_gives_no_rule_for_a_path_that_is_not_an_address() -> None:
    panel, _ = make_panel()

    assert answer(panel, "/shieldon/api/rules/1.2.3.4.5")[0] == 404


def test_leaves_the_edge_out_of_the_rules_when_its_state_cannot_be_read() -> None:
    panel, _ = make_panel(edge_state=Unreadable())

    status, body = answer(panel, "/shieldon/api/rules")

    assert status == 200
    assert body["meta"]["total"] == 15
    assert {rule["edge"] for rule in body["data"]} == {None}


def test_shows_the_edge_s_setup_when_its_syncs_cannot_be_read() -> None:
    panel, _ = make_panel(edge_state=UnreadableSyncs())

    status, body = answer(panel, "/shieldon/api/edge")

    assert status == 200
    assert body["syncs"] is None
    assert body["drivers"] == ["cloudflare"]


def test_says_why_the_edge_cannot_be_set_up_when_the_settings_cannot_be_read() -> None:
    panel, _ = make_panel(settings=Unreadable())

    status, body = answer(panel, "/shieldon/api/edge")

    assert status == 200
    assert body["drivers"] == []
    assert body["problems"] == {"edge": "OSError"}


def test_filters_the_log_by_every_field() -> None:
    panel, _ = make_panel()

    status, body = answer(
        panel,
        "/shieldon/api/logs",
        ip="198.51.100.23",
        action="deny",
        reason="ip_denied",
        since="2026-11-01",
        until="2026-12-02T00:00:00Z",
        per_page="5",
    )

    assert status == 200
    assert {(entry["ip"], entry["action"]) for entry in body["data"]} <= {("198.51.100.23", "deny")}


def test_offers_the_probe_groups_a_setting_switches_with_those_it_holds() -> None:
    settings = InMemorySettingsRepository()
    settings.put({"probes.disabled_groups": ["wordpress", "retired"]})
    panel, _ = make_panel(settings=settings)

    status, body = answer(panel, "/shieldon/api/settings")
    choices = {entry["key"]: entry["choices"] for entry in body["settings"]}

    assert status == 200
    assert choices["probes.enabled_groups"] == ["php_files"]
    assert choices["probes.disabled_groups"][-1] == "retired"
    assert "php_files" not in choices["probes.disabled_groups"]


def test_lists_a_secret_only_to_whom_may_see_the_credentials() -> None:
    panel, _ = make_panel()
    panel.accounts.create(
        "sam", "Sam", "a long password", Role.VIEWER, Permissions.of(["settings:view"])
    )

    owner = answer(panel, "/shieldon/api/settings")[1]["settings"]
    viewer = answer(panel, "/shieldon/api/settings", "sam")[1]["settings"]

    assert "edge.providers.cloudflare.api_token" in {entry["key"] for entry in owner}
    assert "edge.providers.cloudflare.api_token" not in {entry["key"] for entry in viewer}
