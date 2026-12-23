"""The panel's changes past what the contract's cases cover: each refusal, each race, each store.

Every test signs in through the API (``Client``) on the seed's panel
(``make_panel()``) and sends what a page would send; the contract's
cases (``test_contract_cases.py``) cover the answers PHP recorded.
"""

import json
import logging
from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from tests.fakes.logo_files import LogoFiles
from tests.fakes.panel_cases import BOUNDARY, Client
from tests.fakes.panels import (
    NOW,
    make_panel,
    seed_components,
    seed_edge,
    seed_rules,
    seed_settings,
)

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.components.component import Component
from shieldon.edge.edge_sync_result import EdgeSyncResult
from shieldon.enums.audit_event import AuditEvent
from shieldon.enums.rule_type import RuleType
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.events.expired_pruned import ExpiredPruned
from shieldon.http.edge_ranges import EdgeRanges
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.panel.firewall.edge_ranges_source import InMemoryEdgeRanges, ShippedEdgeRanges
from shieldon.panel.firewall.edge_syncs import EdgeSyncs
from shieldon.pipeline.pipeline_catalog import DEFAULT_STAGES
from shieldon.settings.invalid_setting import InvalidSetting
from shieldon.storage.in_memory_component_repository import InMemoryComponentRepository
from shieldon.storage.in_memory_edge_state_repository import InMemoryEdgeStateRepository
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository
from shieldon.storage.in_memory_settings_repository import InMemorySettingsRepository


def signed(username: str = "ada", *, sudo: bool = True, **options: Any) -> Client:
    panel, clock = make_panel(**options)
    client = Client(panel, clock)

    if not sudo:
        clock.advance(-20 * 60)

    client.sign_in(username)

    if not sudo:
        clock.advance(20 * 60)

    return client


def send(client: Client, method: str, path: str, body: Any = None, **spec: Any) -> tuple[int, Any]:
    if body is not None:
        spec["body"] = body

    response = client.send({"method": method, "path": path, **spec})

    return response.status, json.loads(response.body) if response.body else None


def pipeline(client: Client) -> dict[str, Any]:
    status, state = send(client, "GET", "/api/components")
    assert status == 200

    return state  # type: ignore[no-any-return]


def errors(answer: Any) -> dict[str, list[str]]:
    return answer["errors"]  # type: ignore[no-any-return]


def stored(client: Client) -> InMemorySettingsRepository:
    settings = client.panel.options.settings
    assert isinstance(settings, InMemorySettingsRepository)

    return settings


def built(client: Client) -> InMemoryComponentRepository:
    components = client.panel.options.components
    assert isinstance(components, InMemoryComponentRepository)

    return components


def events(client: Client) -> list[str]:
    return client.panel.options.audit.events()  # type: ignore[attr-defined, no-any-return]


# The seed's order (component:1 first) shadows the IP lists and the stored
# rules: errors, which any order still holding them is refused for.
FIXED = [
    "ip",
    "rule_list",
    "component:1",
    "trusted_bots",
    "honeypot",
    "probes",
    "user_agent",
    "header",
    "rdns",
    "component:2",
    "frequency",
    "cookie",
    "referer",
    "multi_session",
    "session_limit",
]
OFF = ["rdns", "frequency", "referer", "multi_session", "session_limit"]


class Refusing(InMemorySettingsRepository):  # type: ignore[misc]
    """Settings whose store refuses every write, as a database's constraint would."""

    def put(self, values: Mapping[str, object]) -> None:
        key = next(iter(values))
        msg = f'Setting "{key}" cannot be stored.'
        raise InvalidSetting(msg, key)


def refusing() -> Refusing:
    """The seed's settings, in a store that refuses any change."""
    seeded = InMemorySettingsRepository()
    seed_settings(seeded)
    settings = Refusing()
    InMemorySettingsRepository.put(settings, seeded.all())

    return settings


class Racing(InMemoryRuleRepository):  # type: ignore[misc]
    """Rules that someone else deletes between the panel's read and its delete."""

    def delete(self, ip: str, *types: RuleType) -> bool:
        return False


# The pipeline and the components.


def test_an_order_the_judge_refuses_answers_its_findings_and_stores_nothing() -> None:
    client = signed()
    state = pipeline(client)
    order = [stage["id"] for stage in state["stages"]]

    status, answer = send(
        client, "PUT", "/api/components/pipeline", {"order": order, "disabled": OFF}
    )

    assert status == 422
    assert answer["errors"]["order"] == [answer["message"]]
    assert {finding["problem"] for finding in answer["findings"]} >= {"allow_list_shadowed"}
    assert pipeline(client)["version"] == state["version"]


def test_an_order_the_settings_store_refuses_is_422_under_the_setting() -> None:
    client = signed(settings=refusing())

    status, answer = send(
        client, "PUT", "/api/components/pipeline", {"order": FIXED, "disabled": OFF}
    )

    assert status == 422
    assert list(errors(answer)) == ["pipeline.order"]


def test_saving_the_order_in_force_records_nothing() -> None:
    client = signed()
    assert (
        send(client, "PUT", "/api/components/pipeline", {"order": FIXED, "disabled": OFF})[0] == 200
    )
    before = events(client)

    status, _ = send(client, "PUT", "/api/components/pipeline", {"order": FIXED, "disabled": OFF})

    assert status == 200
    assert events(client) == before


def test_a_reset_that_switches_the_stored_rules_off_needs_sudo_mode() -> None:
    # The configuration leaves the stored rules out while bans are on; the
    # panel switched them on: a reset loosens the firewall.
    settings = InMemorySettingsRepository()
    seed_settings(settings)
    enabled = settings.get("pipeline.enabled")
    assert isinstance(enabled, list)
    settings.put({"pipeline.enabled": [*enabled, "rule_list"]})
    client = signed(
        sudo=False,
        settings=settings,
        stages=[stage for stage in DEFAULT_STAGES if stage is not RuleListRule],
    )

    status, answer = send(client, "DELETE", "/api/components/pipeline")

    assert (status, answer["reason"]) == (423, "confirm")


def test_a_reset_with_nothing_stored_records_nothing() -> None:
    client = signed()
    assert send(client, "DELETE", "/api/components/pipeline")[0] == 200
    before = events(client)

    assert send(client, "DELETE", "/api/components/pipeline")[0] == 200
    assert events(client) == before


COMPONENT: dict[str, Any] = {
    "name": "Old admin paths",
    "description": "",
    "match": "any",
    "action": "deny",
    "conditions": [{"field": "path", "operator": "prefix", "value": "/old-admin"}],
}


def test_no_component_is_made_past_the_most_a_site_may_build() -> None:
    client = signed()
    components = built(client)

    while components.count() < 100:
        send(client, "POST", "/api/components", COMPONENT)

    status, answer = send(client, "POST", "/api/components", COMPONENT)

    assert status == 422
    assert "at most 100 components" in errors(answer)["name"][0]


@pytest.mark.parametrize(
    ("conditions", "field"),
    [
        ({"a": {"field": "path", "operator": "prefix", "value": "/x"}}, "conditions"),
        (["path"], "conditions.0"),
    ],
)
def test_a_component_s_conditions_must_be_a_list_of_objects(conditions: object, field: str) -> None:
    status, answer = send(
        signed(), "POST", "/api/components", {**COMPONENT, "conditions": conditions}
    )

    assert status == 422
    assert list(errors(answer)) == [field]


@pytest.mark.parametrize("id", ["0", "abc", "-1"])
def test_a_component_s_id_that_is_no_number_is_404(id: str) -> None:
    status, _ = send(signed(), "PUT", f"/api/components/{id}", COMPONENT)

    assert status == 404


def test_a_component_whose_stored_row_does_not_fit_cannot_be_changed_only_deleted() -> None:
    client = signed()
    built(client).put(7, {"name": "Broken", "conditions": "nope"})

    status, answer = send(client, "PUT", "/api/components/7", COMPONENT)
    assert status == 422
    assert "delete it and build it again" in errors(answer)["name"][0]

    status, _ = send(client, "DELETE", "/api/components/7")
    assert status == 204
    assert events(client)[-1] == AuditEvent.COMPONENT_DELETED.value


def test_a_component_that_is_on_and_shadows_the_rules_is_refused_when_changed() -> None:
    client = signed()

    status, answer = send(
        client,
        "PUT",
        "/api/components/1",
        {**COMPONENT, "name": "Still first"},
    )

    assert status == 422
    assert {(f["problem"], f["other"]) for f in answer["findings"]} >= {
        ("allow_list_shadowed", "component:1")
    }


class Vanishing(InMemoryComponentRepository):  # type: ignore[misc]
    """Components that someone else deletes between the panel's read and its update."""

    def update(self, component: Component) -> bool:
        return False


def test_a_component_deleted_meanwhile_is_404() -> None:
    components = Vanishing()
    seed_components(components)
    client = signed(components=components)
    send(client, "PUT", "/api/components/pipeline", {"order": FIXED, "disabled": OFF})

    status, _ = send(client, "PUT", "/api/components/2", {**COMPONENT, "action": "challenge"})

    assert status == 404


def test_deleting_the_component_that_moved_the_order_forgets_the_order() -> None:
    client = signed()
    moved = [stage for stage in FIXED if stage != "component:1"] + ["component:1"]
    assert (
        send(client, "PUT", "/api/components/pipeline", {"order": moved, "disabled": OFF})[0] == 200
    )
    settings = stored(client)
    assert settings.get("pipeline.order") is not None

    status, _ = send(client, "DELETE", "/api/components/1")

    assert status == 204
    assert settings.get("pipeline.order") is None


# The settings.


def test_a_key_to_forget_must_be_a_string() -> None:
    status, answer = send(signed(), "PUT", "/api/settings", {"values": {}, "forget": [3]})

    assert status == 422
    assert list(errors(answer)) == ["forget.0"]


def test_a_credential_needs_its_own_permission() -> None:
    client = signed()
    send(
        client,
        "PUT",
        "/api/users/5",
        {"name": "Nora", "role": "viewer", "permissions": ["settings:view", "settings:update"]},
    )
    nora = Client(client.panel, client.clock)
    nora.sign_in("nora")

    status, answer = send(
        nora,
        "PUT",
        "/api/settings",
        {"values": {"edge.providers.cloudflare.api_token": "another-token"}, "forget": []},
    )

    assert status == 403
    assert answer["permission"] == "edge_credentials:update"


@pytest.mark.parametrize(
    ("values", "key"),
    [
        ({"captcha.driver": "nope"}, "values"),
        (
            {"edge.providers.google.credentials": "/etc/key.json"},
            "edge.providers.google.credentials",
        ),
        ({"edge.drivers": ["cloudflare", "nope"]}, "edge.drivers"),
        ({"edge.providers.cloudflare.list_id": None}, "edge.providers.cloudflare.list_id"),
        ({"probes.patterns": ["(("]}, "probes.patterns"),
        ({"probes.patterns": ["/a"]}, "probes.patterns"),
        ({"probes.exceptions": ["/x/../wp-admin"]}, "probes.exceptions"),
        ({"probes.exceptions": [f"/wp-a{i}" for i in range(5001)]}, "probes.exceptions"),
        ({"probes.disabled_groups": ["nope"]}, "probes.disabled_groups"),
        ({"probes.enabled_groups": ["nope"]}, "probes.enabled_groups"),
    ],
)
def test_a_change_that_would_break_the_firewall_is_refused_under_its_setting(
    values: dict[str, object], key: str
) -> None:
    status, answer = send(signed(), "PUT", "/api/settings", {"values": values, "forget": []})

    assert status == 422, answer
    assert list(errors(answer)) == [key]


def test_a_google_key_that_is_json_and_probes_that_fit_are_stored() -> None:
    client = signed()

    status, answer = send(
        client,
        "PUT",
        "/api/settings",
        {
            "values": {
                "edge.providers.google.credentials": '{"type": "service_account"}',
                "probes.patterns": ["/wp-login.php"],
                "probes.exceptions": ["/wp-login.php/ok"],
            },
            "forget": [],
        },
    )

    assert status == 200, answer


def test_a_credential_that_cannot_be_opened_is_refused_under_it() -> None:
    client = signed()
    stored(client).put({"edge.providers.cloudflare.api_token": "not sealed"})

    status, answer = send(
        client, "PUT", "/api/settings", {"values": {"edge.drivers": ["cloudflare"]}, "forget": []}
    )

    assert status == 422
    assert list(errors(answer)) == ["edge.providers.cloudflare.api_token"]


# The rules.


def test_a_rule_lifted_meanwhile_is_404_and_a_bad_address_in_the_path_too() -> None:
    rules = Racing(FrozenClock(NOW))
    seed_rules(rules)
    client = signed(rules=rules)

    assert send(client, "DELETE", "/api/rules/203.0.113.9")[0] == 404
    assert send(client, "PUT", "/api/rules/nope", {"type": "deny"})[0] == 404


def test_a_new_rule_needs_its_address() -> None:
    status, answer = send(signed(), "POST", "/api/rules", {"type": "deny"})

    assert status == 422
    assert list(errors(answer)) == ["ip"]


@pytest.mark.parametrize(
    ("body", "fields"),
    [
        ({"ip": "192.0.2.1", "type": "deny"}, ["ip"]),
        ({"type": "deny", "seconds": "soon"}, ["seconds"]),
        ({"type": "deny", "seconds": 0}, ["seconds"]),
        ({"type": "deny", "seconds": 10**12}, ["seconds"]),
    ],
)
def test_a_rule_s_input_is_refused_as_laravel_words_it(body: object, fields: list[str]) -> None:
    status, answer = send(signed(), "PUT", "/api/rules/192.0.2.1", body)

    assert status == 422
    assert list(errors(answer)) == fields


@pytest.mark.parametrize("seconds", [60, 60.0, " 60 ", "+60"])
def test_a_rule_s_seconds_are_an_integer_however_sent(seconds: object) -> None:
    status, answer = send(
        signed(), "PUT", "/api/rules/192.0.2.1", {"type": "deny", "seconds": seconds}
    )

    assert status == 200, answer
    assert answer["data"]["expires_at"] is not None


@pytest.mark.parametrize(("flag", "reset"), [("0", False), ("yes", True), (False, False)])
def test_a_ban_lifted_resets_its_counts_unless_asked_not_to(flag: object, reset: bool) -> None:
    client = signed()

    status, _ = send(client, "DELETE", "/api/rules/203.0.113.9", {"reset_counters": flag})

    assert status == 204
    assert client.panel.options.audit.records[-1].after == {"reset_counters": reset}  # type: ignore[attr-defined]


# The edge.


class Recording(InMemoryEdgeStateRepository):  # type: ignore[misc]
    """An edge state that counts the syncs recorded, or fails to record one."""

    def __init__(self, failure: str | None = None) -> None:
        super().__init__()
        self.failure: str | None = None
        self.recorded = 0
        seed_edge(self)
        self.recorded = 0
        self.failure = failure

    def record(self, result: EdgeSyncResult, at: datetime) -> None:
        if self.failure is not None:
            raise OSError(self.failure)

        self.recorded += 1
        super().record(result, at)


def test_a_sync_with_no_driver_on_is_422_and_one_that_fails_is_500_without_its_details(
    caplog: pytest.LogCaptureFixture,
) -> None:
    client = signed()
    stored(client).put({"edge.drivers": []})
    status, answer = send(client, "POST", "/api/edge/sync")
    assert status == 422
    assert answer["message"] == "No edge firewall is switched on."

    client = signed(edge_state=Recording("disk full at /secret/path"))

    with caplog.at_level(logging.ERROR, "shieldon.panel"):
        status, answer = send(client, "POST", "/api/edge/sync")

    assert status == 500
    assert "/secret/path" not in json.dumps(answer)
    assert "/secret/path" not in caplog.text
    assert "could not sync the edge: OSError" in caplog.text


def test_a_failed_sync_after_a_change_is_logged_and_the_change_kept(
    caplog: pytest.LogCaptureFixture,
) -> None:
    client = signed(edge_state=Recording("disk full"))

    with caplog.at_level(logging.ERROR, "shieldon.panel"):
        status, _ = send(client, "POST", "/api/rules", {"ip": "192.0.2.200", "type": "deny"})

    assert status == 201
    assert "could not sync the edge after a change: OSError" in caplog.text
    assert send(client, "GET", "/api/rules/192.0.2.200")[0] == 200


def test_a_sync_runs_after_expired_rules_are_pruned_only_when_some_were() -> None:
    state = Recording()
    client = signed(edge_state=state)
    syncs = EdgeSyncs.of(client.panel.firewall, client.clock)

    syncs.dispatch(ExpiredPruned(0, 0))
    assert state.recorded == 0

    syncs.dispatch(ExpiredPruned(1, 0))
    assert state.recorded == 1


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"addresses": ["192.0.2.1"], "keep_ban": "maybe"}, "keep_ban"),
        ({"addresses": [""], "keep_ban": False}, "addresses.0"),
        ({"addresses": [7], "keep_ban": False}, "addresses.0"),
        ({"addresses": ["1" * 65], "keep_ban": False}, "addresses.0"),
        ({"addresses": ["192.0.2.1", "192.0.2.1"], "keep_ban": False}, "addresses.1"),
    ],
)
def test_the_blocklist_s_removal_is_refused_as_laravel_words_it(body: object, field: str) -> None:
    status, answer = send(signed(), "POST", "/api/edge/blocklist/remove", body)

    assert status == 422
    assert list(errors(answer)) == [field]


def test_an_address_kept_off_that_the_settings_refuse_is_422_under_the_setting() -> None:
    client = signed(settings=refusing())

    status, answer = send(
        client, "POST", "/api/edge/blocklist/remove", {"addresses": ["192.0.2.1"], "keep_ban": True}
    )

    assert status == 422
    assert list(errors(answer)) == ["edge.never_block"]


def test_an_address_with_no_ban_is_missing_from_the_lifted() -> None:
    status, answer = send(
        signed(),
        "POST",
        "/api/edge/blocklist/remove",
        {"addresses": ["203.0.113.9", "192.0.2.250"], "keep_ban": False},
    )

    assert status == 200
    assert (answer["lifted"], answer["missing"]) == (["203.0.113.9"], ["192.0.2.250"])


@pytest.mark.parametrize(
    ("ranges", "field"),
    [([None], "ranges.0"), ([3], "ranges.0"), (["1" * 65], "ranges.0")],
)
def test_a_range_is_refused_as_laravel_words_it(ranges: list[object], field: str) -> None:
    status, answer = send(signed(), "POST", "/api/edge/ranges/cloudflare", {"ranges": ranges})

    assert status == 422
    assert list(errors(answer)) == [field]


def test_ranges_none_of_which_is_listed_or_every_one_of_which_is_cannot_be_removed() -> None:
    client = signed()

    status, answer = send(
        client, "DELETE", "/api/edge/ranges/cloudflare", {"ranges": ["8.8.8.0/24"]}
    )
    assert status == 422
    assert "None of these ranges" in errors(answer)["ranges"][0]

    _, listed = send(client, "GET", "/api/edge/ranges/cloudflare")
    status, answer = send(
        client, "DELETE", "/api/edge/ranges/cloudflare", {"ranges": listed["data"]}
    )
    assert status == 422
    assert "At least one Cloudflare range must stay" in errors(answer)["ranges"][0]


def test_shipped_ranges_are_edited_in_their_directory_and_forgotten_there(tmp_path: Path) -> None:
    source = ShippedEdgeRanges(str(tmp_path))
    edge = TrustedEdge.CLOUDFLARE

    kept = source.put(edge, ["173.245.48.0/20"], "2026-12-01", "https://example.com", "2026-12-24")
    assert kept.ranges == ("173.245.48.0/20",)
    assert kept.edited == "2026-12-24"
    assert json.loads(Path(EdgeRanges.file(edge, str(tmp_path))).read_text())["edited"] == (
        "2026-12-24"
    )
    assert source.ranges(edge) == kept

    assert source.forget(edge) == EdgeRanges.shipped(edge)
    assert source.forget(edge) == EdgeRanges.shipped(edge)
    assert source.ranges(edge) == EdgeRanges.shipped(edge)


def test_shipped_ranges_without_a_directory_keep_no_edit() -> None:
    with pytest.raises(RuntimeError, match="No directory keeps the edge ranges"):
        ShippedEdgeRanges().put(TrustedEdge.CLOUDFLARE, ["173.245.48.0/20"], "", "")

    with pytest.raises(RuntimeError, match="No directory keeps the edge ranges"):
        ShippedEdgeRanges("").forget(TrustedEdge.CLOUDFLARE)


def test_shipped_ranges_that_cannot_be_deleted_say_so(tmp_path: Path) -> None:
    file = Path(EdgeRanges.file(TrustedEdge.CLOUDFLARE, str(tmp_path)))
    file.mkdir()

    with pytest.raises(RuntimeError, match="could not be deleted"):
        ShippedEdgeRanges(str(tmp_path)).forget(TrustedEdge.CLOUDFLARE)


def test_an_edit_with_no_directory_answers_502_saying_so() -> None:
    client = signed(edge_ranges=ShippedEdgeRanges())

    status, answer = send(client, "POST", "/api/edge/ranges/cloudflare", {"ranges": ["8.8.8.0/24"]})

    assert status == 502
    assert "ShippedEdgeRanges(directory)" in answer["message"]


def test_in_memory_ranges_keep_the_edit_in_the_process() -> None:
    source = InMemoryEdgeRanges()
    kept = source.put(TrustedEdge.CLOUDFLARE, ["173.245.48.0/20"], "2026-12-01", "x", "2026-12-24")

    assert source.ranges(TrustedEdge.CLOUDFLARE) == kept
    assert kept.edited == "2026-12-24"


# The logo.


def upload(client: Client, body: bytes, content_type: str) -> tuple[int, Any]:
    request = client.request({"method": "POST", "path": "/api/logo"})
    request = replace(request, headers={**request.headers, "content-type": content_type}, body=body)
    response = client.panel.handle(request)

    return response.status, json.loads(response.body)


def part(name: str, data: bytes, filename: str | None = "logo.png") -> bytes:
    disposition = f'form-data; name="{name}"' + (
        "" if filename is None else f'; filename="{filename}"'
    )

    return (
        (
            f"--{BOUNDARY}\r\nContent-Disposition: {disposition}\r\n"
            "Content-Type: application/octet-stream\r\n\r\n"
        ).encode()
        + data
        + b"\r\n"
    )


MULTIPART = f"multipart/form-data; boundary={BOUNDARY}"


@pytest.mark.parametrize(
    ("body", "content_type", "message"),
    [
        (b'{"logo": 1}', "application/json", "The logo field is required."),
        (part("other", LogoFiles.png()) + f"--{BOUNDARY}--\r\n".encode(), MULTIPART, "required"),
        (part("logo", b"x", None) + f"--{BOUNDARY}--\r\n".encode(), MULTIPART, "must be a file"),
        (part("logo", b"") + f"--{BOUNDARY}--\r\n".encode(), MULTIPART, "must be a file"),
        (b"no parts at all", MULTIPART, "required"),
        (part("logo", b"GIF89a") + f"--{BOUNDARY}--\r\n".encode(), MULTIPART, "PNG, JPEG"),
        (part("logo", b"x" * 262_145) + f"--{BOUNDARY}--\r\n".encode(), MULTIPART, "256 KB"),
    ],
)
def test_a_logo_upload_is_refused_under_logo(body: bytes, content_type: str, message: str) -> None:
    status, answer = upload(signed(), body, content_type)

    assert status == 422
    assert message in errors(answer)["logo"][0]


def test_a_logo_uploaded_is_served_and_recorded_and_its_removal_too() -> None:
    client = signed()
    body = part("other", b"x", None) + part("logo", LogoFiles.png())

    status, answer = upload(client, body + f"--{BOUNDARY}--\r\n".encode(), MULTIPART)

    assert status == 200
    assert answer["custom"] is True
    assert client.panel.options.audit.records[-1].after == {  # type: ignore[attr-defined]
        "format": "png",
        "bytes": len(LogoFiles.png()),
    }
    assert send(client, "DELETE", "/api/logo")[1]["custom"] is False
    assert events(client)[-1] == AuditEvent.LOGO_DELETED.value


# The users.


def test_a_role_and_a_permission_must_be_strings() -> None:
    client = signed()

    status, answer = send(client, "PUT", "/api/users/two-factor-policy", {"roles": [1]})
    assert status == 422
    assert list(errors(answer)) == ["roles.0"]

    status, answer = send(
        client, "PUT", "/api/users/4", {"name": "", "role": "viewer", "permissions": [1]}
    )
    assert status == 422
    assert list(errors(answer)) == ["permissions.0"]


def test_roles_and_permissions_sent_as_json_objects_are_read_as_lists() -> None:
    client = signed()

    status, answer = send(
        client, "PUT", "/api/users/two-factor-policy", {"roles": {"a": "admin", "b": "owner"}}
    )
    assert (status, answer) == (200, {"policy": {"roles": ["owner", "admin"]}})

    status, answer = send(
        client,
        "PUT",
        "/api/users/4",
        {"name": "", "role": "viewer", "permissions": {"x": "logs:view"}},
    )
    assert status == 200
    assert answer["data"]["permissions"] == ["logs:view"]


def test_saving_an_account_or_the_policy_unchanged_records_nothing() -> None:
    client = signed()
    send(client, "PUT", "/api/users/two-factor-policy", {"roles": ["owner"]})
    send(client, "PUT", "/api/users/4", {"name": "Vera Viewer", "role": "viewer"})
    before = events(client)

    send(client, "PUT", "/api/users/two-factor-policy", {"roles": ["owner"]})
    send(client, "PUT", "/api/users/4", {"name": "Vera Viewer", "role": "viewer"})

    assert events(client) == before


def test_an_owner_may_be_demoted_while_another_is_left() -> None:
    client = signed()
    send(client, "PUT", "/api/users/2", {"name": "Alan Admin", "role": "owner"})

    status, answer = send(client, "PUT", "/api/users/2", {"name": "Alan Admin", "role": "admin"})
    assert status == 200, answer

    status, answer = send(client, "PUT", "/api/users/1", {"name": "x" * 101, "role": "owner"})
    assert status == 422
    assert list(errors(answer)) == ["name"]


def test_a_deleted_account_s_session_ends() -> None:
    client = signed()
    vera = Client(client.panel, client.clock)
    vera.sign_in("vera")

    assert send(client, "DELETE", "/api/users/4")[0] == 204
    assert send(vera, "GET", "/api/account")[0] == 401
