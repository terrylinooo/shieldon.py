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
from shieldon.enums.reason import Reason
from shieldon.enums.rule_type import RuleType
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.stage_description import StageDescription
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.panel.firewall.edge_blocklist_view import EdgeBlocklistView
from shieldon.panel.firewall.edge_ranges_source import ShippedEdgeRanges
from shieldon.panel.firewall.edge_setup import EdgeSetup
from shieldon.panel.firewall.edge_status import EdgeStatus, ProviderPlace
from shieldon.panel.firewall.pipeline_catalog import PipelineCatalog
from shieldon.panel.firewall.stage_factory import StageFactory
from shieldon.pipeline.builtin_stages import BuiltinStages
from shieldon.pipeline.pipeline_entry import PipelineEntry
from shieldon.rules.rule import Rule
from shieldon.settings.settings import Settings
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.storage.in_memory_component_repository import InMemoryComponentRepository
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


class AppStage:
    """An app's stage, as the tester builds it: it denies every request."""

    def __init__(self, reason: Reason = Reason.MANUAL_BAN) -> None:
        self.reason = reason

    def inspect(self, visitor: Visitor) -> Verdict | None:
        return Verdict.deny(self.reason, "app")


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


def entry_of(stage: type) -> PipelineEntry:
    layout = PipelineCatalog([stage], InMemoryComponentRepository()).layout(settings())

    return next(entry for entry in layout.entries if entry.stage_class is stage)


def test_builds_an_app_s_stage_with_its_builder_or_its_class() -> None:
    entry = entry_of(AppStage)
    layout = PipelineCatalog([AppStage], InMemoryComponentRepository()).layout(settings())

    built = StageFactory(settings()).build(entry, layout)
    assert isinstance(built, AppStage)
    assert built.reason is Reason.MANUAL_BAN

    made = StageFactory(settings(), build_app_stage=lambda cls: AppStage(Reason.HONEYPOT))
    built = made.build(entry, layout)
    assert isinstance(built, AppStage)
    assert built.reason is Reason.HONEYPOT


def test_refuses_a_built_in_stage_not_checked_in_memory_and_an_entry_of_nothing() -> None:
    layout = PipelineCatalog([RuleListRule], InMemoryComponentRepository()).layout(settings())
    entry = entry_of(RuleListRule)

    assert BuiltinStages.is_builtin(RuleListRule)
    with pytest.raises(ValueError, match="is not checked in memory"):
        StageFactory(settings()).build(entry, layout)

    nothing = PipelineEntry(StageDescription.for_class("nothing"), entry.source, True)
    with pytest.raises(ValueError, match="neither a component nor a stage class"):
        StageFactory(settings()).build(nothing, layout)


def test_builds_the_honeypot_on_its_trap_file(tmp_path: Any) -> None:
    file = tmp_path / "traps.json"
    made = StageFactory(settings(honeypot={"file": str(file)}))

    assert isinstance(made.honeypot_rule(True), HoneypotRule)
    assert made.honeypot_rule(False) is not None
    assert StageFactory(settings()).honeypot_rule(False).inspect(Visitor("192.0.2.1")) is None


def test_builds_the_user_agent_and_header_rules() -> None:
    made = StageFactory(
        settings(
            rules={
                "user_agent": {"deny": ["curl"]},
                "header": {"deny": {"X-A": "bad", "X-B": ["worse"]}, "require": ["Accept"]},
            }
        )
    )

    assert made.user_agent_rule().inspect(Visitor("192.0.2.1", "curl/8")) is not None
    assert made.header_rule().inspect(Visitor("192.0.2.1", headers={"x-b": "worse"})) is not None

    with pytest.raises(ValueError, match=r"rules.header.deny.X-A must be a string or a list"):
        StageFactory(settings(rules={"header": {"deny": {"X-A": 5}}})).header_rule()


def test_refuses_probe_groups_that_do_not_fit() -> None:
    with pytest.raises(ValueError, match=r'must map group names .* "Bad" given'):
        StageFactory(settings(probes={"extra": {"Bad": ["/x"]}})).probe_groups()

    with pytest.raises(ValueError, match=r"probes.extra.mine must be a list of strings"):
        StageFactory(settings(probes={"extra": {"mine": [1]}})).probe_groups()

    groups = StageFactory(settings(probes={"catalogue": {"mine": ["/x"]}})).probe_groups()
    assert groups == {"mine": ["/x"]}


def test_reads_the_ranges_shieldon_ships() -> None:
    assert ShippedEdgeRanges().ranges(TrustedEdge.CLOUDFLARE).ranges
