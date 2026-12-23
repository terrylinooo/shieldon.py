"""The edge's and the pipeline's read-only pages: what the cases leave out."""

import json
from collections.abc import Sequence
from datetime import datetime
from typing import Any, cast

import pytest
from tests.fakes.panel_cases import Client
from tests.fakes.panels import SEED, make_panel, seed_settings
from tests.panel.test_auth_api import client, get, post
from tests.panel.test_system_report import checks

from shieldon.edge.invalid_edge_setting import InvalidEdgeSetting
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.enums.rule_type import RuleType
from shieldon.enums.stage_cost import StageCost
from shieldon.enums.stage_kind import StageKind
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.inspection.stage_description import StageDescription
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.panel.firewall.edge_blocklist_view import EdgeBlocklistView
from shieldon.panel.firewall.edge_ranges_source import ShippedEdgeRanges
from shieldon.panel.firewall.edge_setup import EdgeSetup
from shieldon.panel.firewall.edge_status import EdgeStatus, ProviderPlace
from shieldon.pipeline.stage_context import StageContext
from shieldon.rules.rule import Rule
from shieldon.settings.settings import Settings
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.storage.in_memory_edge_state_repository import InMemoryEdgeStateRepository
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository
from shieldon.storage.in_memory_settings_repository import InMemorySettingsRepository

NOW = datetime.fromisoformat(SEED["now"])
TRIAL = "/api/components/trial"


def settings(**values: object) -> Settings:
    return Settings.resolve(values, {}, SettingsSchema.defaults())


def stored(**values: object) -> InMemorySettingsRepository:
    """The seed's stored settings, with ``values`` over them."""
    store = InMemorySettingsRepository()
    seed_settings(store)
    store.put(values)

    return store


def query(signed: Client, path: str, **values: str) -> tuple[int, Any]:
    answer = signed.send({"method": "GET", "path": path, "query": values})

    return answer.status, json.loads(answer.body)


def errors(answer: tuple[int, Any]) -> dict[str, list[str]]:
    status, data = answer
    assert status == 422, data

    return dict(data["errors"])


def test_tries_a_user_agent_given_as_a_header_and_an_order_being_edited() -> None:
    signed = client("ada")
    status, data = post(
        signed,
        TRIAL,
        {"ip": "192.0.2.10", "path": "/old-admin/x", "headers": {"User-Agent": "curl/8"}},
    )

    assert status == 200
    assert data["stage"] == "component:1"
    assert data["verdict"]["action"] == "deny"

    # The order being edited, the component switched off: the request passes it.
    _, layout = get(signed, "/api/components")
    order = [stage["id"] for stage in layout["stages"]]
    status, data = post(
        signed,
        TRIAL,
        {"ip": "192.0.2.10", "path": "/old-admin/x", "order": order, "disabled": ["component:1"]},
    )

    assert status == 200
    assert data["stage"] != "component:1"
    assert {step["stage"]: step["outcome"] for step in data["steps"]}["component:1"] == "off"


def test_refuses_a_header_that_is_no_string_or_too_long_and_an_order_it_cannot_arrange() -> None:
    signed = client("ada")

    assert errors(post(signed, TRIAL, {"ip": "192.0.2.10", "headers": {"X-A": 5}})) == {
        "headers.X-A": ["The headers.X-A field must be a string."]
    }
    assert errors(post(signed, TRIAL, {"ip": "192.0.2.10", "headers": {"X-A": "a" * 1025}})) == {
        "headers.X-A": ["The headers.X-A field must not be greater than 1024 characters."]
    }
    assert errors(post(signed, TRIAL, {"ip": "192.0.2.10", "headers": ["a"]})) == {
        "headers": ['Header names are letters, digits and "-" (at most 64).']
    }
    assert list(
        errors(
            post(signed, "/api/components/pipeline/check", {"order": ["Nothing"], "disabled": []})
        )
    ) == ["order"]


def test_refuses_a_probe_test_s_method_that_is_no_word() -> None:
    signed = client("ada")

    assert errors(post(signed, "/api/components/probes/test", {"path": "/", "method": "G T"})) == {
        "method": ["The method field format is invalid."]
    }


def test_refuses_a_blocklist_search_no_address_has_and_a_range_check_without_an_address() -> None:
    signed = client("ada")

    assert list(errors(query(signed, "/api/edge/blocklist/cloudflare", search="zz"))) == ["search"]
    assert errors(get(signed, "/api/edge/ranges/cloudflare/check")) == {
        "ip": ["The ip field is required."]
    }


def test_refuses_a_provider_that_is_no_driver_or_has_no_credentials() -> None:
    panel, _ = make_panel()
    edge = panel.firewall.edge

    assert isinstance(edge, EdgeSetup)
    with pytest.raises(InvalidEdgeSetting, match="is not an edge driver"):
        edge.provider(settings(), "nothing")

    with pytest.raises(InvalidEdgeSetting, match="The Cloudflare edge has no credentials"):
        edge.provider(settings(), "cloudflare")


def test_counts_the_bans_past_the_cap_and_says_why_a_held_entry_goes() -> None:
    signed = client("ada", settings=stored(**{"edge.max_entries": 1}))
    status, data = get(signed, "/api/edge/blocklist/cloudflare")

    assert status == 200
    assert data["meta"]["over_cap"] > 0
    held = {item["cidr"]: item for item in data["data"]}
    assert held["1.0.0.51/32"]["status"] == "removing"
    assert held["1.0.0.51/32"]["reason"] == "over_cap"
    assert held["1.0.0.99/32"]["reason"] == "no_ban"


class MergingStatus:
    """An edge status whose provider holds every ban as one range, as a driver may merge them."""

    def for_provider(
        self, name: str, rules: Sequence[Rule], settings: Settings
    ) -> dict[str, ProviderPlace]:
        return {rule.ip: {"held": False, "reason": None, "cidr": "1.0.0.0/24"} for rule in rules}


def test_counts_one_entry_for_bans_the_provider_holds_as_one() -> None:
    _, clock = make_panel()
    rules = InMemoryRuleRepository(clock)

    for ip in ("1.0.0.7", "1.0.0.8"):
        rules.save(Rule(ip, RuleType.DENY, Reason.MANUAL_BAN, NOW))

    view = EdgeBlocklistView(
        cast(EdgeStatus, MergingStatus()), InMemoryEdgeStateRepository(), rules, clock
    )
    page = view.page("cloudflare", "pending", "", 1, 50, settings())

    assert page["meta"]["counts"]["pending"] == 1  # type: ignore[index]
    assert [item["cidr"] for item in page["data"]] == ["1.0.0.0/24"]  # type: ignore[attr-defined]


def test_warns_of_a_stored_order_naming_a_stage_the_port_does_not_have() -> None:
    panel, _ = make_panel(settings=stored(**{"pipeline.order": ["Nothing", "IpRule"]}))

    assert any("does not have, left out: Nothing" in check[2] for check in checks(panel))


def test_reads_the_ranges_shieldon_ships() -> None:
    assert ShippedEdgeRanges().ranges(TrustedEdge.CLOUDFLARE).ranges


class Geo:
    """An app's stage: denies every request from 203.0.113.0/24."""

    def __init__(self, reason: Reason = Reason.CUSTOM_RULE) -> None:
        self.reason = reason

    @classmethod
    def describe(cls) -> StageDescription:
        return StageDescription(
            id="geo",
            name="Geo",
            description="Denies one block.",
            kind=StageKind.RULE,
            verdicts=[Action.DENY],
            cost=StageCost.MEMORY,
        )

    def inspect(self, visitor: Visitor) -> Verdict | None:
        return Verdict.deny(self.reason, "geo") if visitor.ip.startswith("203.0.113.") else None


def test_tries_an_app_s_stage_built_by_its_factory_as_the_firewall_builds_it() -> None:
    made: list[StageContext] = []

    def geo(context: StageContext) -> Geo:
        made.append(context)
        return Geo(Reason.MANUAL_BAN)

    signed = client("ada", stages=["ip", Geo, "user_agent"], factories={"geo": geo})
    status, data = post(signed, TRIAL, {"ip": "203.0.113.7"})

    assert status == 200, data
    assert data["stage"] == "geo"
    assert data["verdict"]["reason"] == Reason.MANUAL_BAN.value
    assert made[-1].layout.is_enabled("geo")


def test_tries_an_app_s_stage_with_no_factory_built_with_no_argument() -> None:
    signed = client("ada", stages=["ip", Geo])
    status, data = post(signed, TRIAL, {"ip": "203.0.113.7"})

    assert status == 200, data
    assert data["verdict"]["reason"] == Reason.CUSTOM_RULE.value


def test_a_panel_given_no_pipeline_arranges_the_stages_itself_and_says_it_cannot_tell() -> None:
    panel, _ = make_panel(pipeline=None, stages=["ip", Geo])
    signed = Client(panel, make_panel()[1])
    signed.sign_in("ada")
    _, layout = get(signed, "/api/components")

    assert [stage["id"] for stage in layout["stages"]][:2] == ["component:1", "ip"]
    assert "geo" in [stage["id"] for stage in layout["stages"]]
    assert any(
        status == "warn" and "not given the firewall's pipeline" in detail
        for _, status, detail in checks(panel)
    )


def test_says_when_the_stages_in_force_cannot_be_built() -> None:
    def broken(context: StageContext) -> Geo:
        raise ValueError("geo.blocks must be a list of CIDR ranges.")

    panel, _ = make_panel(stages=["ip", Geo], factories={"geo": broken})

    assert any(
        status == "fail" and "cannot be built" in detail and "geo.blocks" in detail
        for _, status, detail in checks(panel)
    )
