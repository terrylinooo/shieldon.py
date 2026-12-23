"""The firewall as the panel reads it: the settings, the pipeline, the edge's setup and status."""

from datetime import datetime
from types import MappingProxyType

from tests.fakes.fake_cloudflare import FakeCloudflare
from tests.fakes.panels import SECRET_KEY, SEED, make_panel, seed_settings, signed_in
from tests.panel.test_read_pages import answer

from shieldon.edge.invalid_edge_setting import InvalidEdgeSetting
from shieldon.enums.reason import Reason
from shieldon.enums.rule_type import RuleType
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.panel.auth.panel_secret_box import PanelSecretBox
from shieldon.panel.firewall.edge_setup import EdgeSetup, describe
from shieldon.panel.firewall.edge_status import EdgeStatus
from shieldon.panel.firewall.panel_settings import APPROVAL_REQUESTED, layered, with_approvals
from shieldon.panel.firewall.pipeline_catalog import PipelineCatalog
from shieldon.panel.firewall.pipeline_catalog import describe as describe_stage
from shieldon.rules.rule import Rule
from shieldon.settings.settings import Settings
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.storage.in_memory_component_repository import InMemoryComponentRepository
from shieldon.storage.in_memory_edge_state_repository import InMemoryEdgeStateRepository
from shieldon.storage.in_memory_settings_repository import InMemorySettingsRepository

NOW = datetime.fromisoformat(SEED["now"])
AZURE = {
    "tenant_id": "00000000-0000-0000-0000-000000000001",
    "client_id": "00000000-0000-0000-0000-000000000002",
    "client_secret": "secret",
    "subscription_id": "00000000-0000-0000-0000-000000000003",
    "resource_group": "group",
    "policy_name": "policy",
    "ipv6": False,
}


def settings(**edge: object) -> Settings:
    return Settings.resolve({"edge": edge}, {}, SettingsSchema.defaults())


def ban(ip: str) -> Rule:
    return Rule(ip, RuleType.DENY, Reason.MANUAL_BAN, NOW)


def test_says_which_credential_cannot_be_opened() -> None:
    stored = InMemorySettingsRepository()
    seed_settings(stored, "another-secret-key-0123456789-abcdefghijk")
    panel, _ = make_panel(settings=stored)

    problems = answer(panel, "/shieldon/api/edge")[1]["problems"]

    assert list(problems) == ["cloudflare"]
    assert "edge.providers.cloudflare.api_token" in problems["cloudflare"]
    assert "cf-token" not in problems["cloudflare"]


def test_names_the_setting_of_an_edge_failure() -> None:
    assert describe(InvalidEdgeSetting("Bad.", "cloudflare_list_id")) == (
        "Bad. (edge.providers.cloudflare.list_id)"
    )
    assert describe(InvalidEdgeSetting("Bad.", "allowed")) == "Bad. (rules.ip.allow)"
    assert describe(InvalidEdgeSetting("Bad.", "never_block")) == "Bad. (edge.never_block)"
    assert describe(InvalidEdgeSetting("Bad.")) == "Bad."
    assert describe(OSError("secret")) == "OSError"


def test_marks_a_ban_an_edge_cannot_hold_and_one_never_pushed() -> None:
    status = EdgeStatus(
        EdgeSetup(FakeCloudflare(), PanelSecretBox(SECRET_KEY)), InMemoryEdgeStateRepository()
    )
    found = status.for_rules(
        [ban("2606:4700::1"), ban("8.8.8.8"), ban("9.9.9.9")],
        settings(drivers=["azure"], providers={"azure": AZURE}, never_block=["8.8.8.0/24"]),
    )

    assert found["2606:4700::1"] == {
        "state": "excluded",
        "reason": "unsupported",
        "providers": {"azure": "excluded"},
    }
    assert found["8.8.8.8"] == {
        "state": "excluded",
        "reason": "never_block",
        "providers": {"azure": "excluded"},
    }
    assert found["9.9.9.9"] == {
        "state": "pending",
        "reason": None,
        "providers": {"azure": "pending"},
    }


def test_layers_the_site_s_configuration_over_the_defaults() -> None:
    base = MappingProxyType({"logs": {"enabled": True, "retention_days": 30}, "enabled": True})

    assert layered(base, {"logs": {"retention_days": 7}, "enabled": False, "new": 1}) == {
        "logs": {"enabled": True, "retention_days": 7},
        "enabled": False,
        "new": 1,
    }


def test_adds_the_approvals_to_the_alert_events_once() -> None:
    schema = with_approvals(SettingsSchema.defaults())

    assert schema.setting("notifications.events").choices[-1] == APPROVAL_REQUESTED
    assert with_approvals(schema) is schema

    bare = SettingsSchema([])

    assert with_approvals(bare) is bare


def test_names_a_stage_without_a_description_by_its_class() -> None:
    class CountryRule:
        pass

    assert describe_stage(CountryRule).name == "CountryRule"
    assert PipelineCatalog([IpRule], InMemoryComponentRepository()).stage_of("nothing.here") is None


def test_shows_the_stages_on_on_the_dashboard() -> None:
    panel, _ = make_panel()
    signed_in(panel, "ada")

    stages = answer(panel, "/shieldon/api/dashboard")[1]["status"]["stages"]

    # The seed's order starts with a component, switched on.
    assert stages[:3] == ["component:1", "IpRule", "RuleListRule"]
