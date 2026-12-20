"""ArrangePipelineTest.php: an administrator rearranges the pipeline."""

from dataclasses import dataclass

import pytest
from tests.fakes.pipelines import Pipelines
from tests.fakes.recording_dispatcher import RecordingDispatcher

from shieldon.actions.arrange_pipeline import ArrangePipeline
from shieldon.actions.update_settings import UpdateSettings
from shieldon.enums.order_problem import OrderProblem
from shieldon.events.settings_updated import SettingsUpdated
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.pipeline.pipeline_layout import PipelineLayout
from shieldon.pipeline.pipeline_refused import PipelineRefused
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.storage.in_memory_settings_repository import InMemorySettingsRepository


@dataclass
class Setup:
    store: InMemorySettingsRepository
    events: RecordingDispatcher
    arrange: ArrangePipeline
    layout: PipelineLayout


@pytest.fixture
def s() -> Setup:
    store = InMemorySettingsRepository()
    events = RecordingDispatcher()
    arrange = ArrangePipeline(UpdateSettings(store, SettingsSchema.defaults(), {}, events))
    layout = Pipelines.layout([IpRule, RuleListRule, FrequencyFilter])

    return Setup(store, events, arrange, layout)


def test_stores_the_order_and_the_stages_switched_against_the_configuration_and_returns_the_warnings(  # noqa: E501
    s: Setup,
) -> None:
    order = [
        "rule_list",
        "ip",
        "trusted_bots",
        "honeypot",
        "probes",
        "user_agent",
        "header",
        "rdns",
        "frequency",
        "session_limit",
        "cookie",
        "referer",
        "multi_session",
    ]
    off = [
        "trusted_bots",
        "honeypot",
        "probes",
        "user_agent",
        "header",
        "rdns",
        "frequency",
        "cookie",
        "referer",
        "multi_session",
    ]

    layout, findings = s.arrange(s.layout, order, off, True)

    assert layout.ids() == order
    assert s.store.all() == {
        "pipeline.order": order,
        "pipeline.enabled": ["session_limit"],
        "pipeline.disabled": ["frequency"],
    }
    assert [finding.problem for finding in findings] == [
        OrderProblem.BANS_OVER_ALLOW_LIST,
        OrderProblem.SESSION_LIMIT_UNGUARDED,
    ]
    assert s.events.events == [
        SettingsUpdated(("pipeline.order", "pipeline.enabled", "pipeline.disabled"), ())
    ]


def test_forgets_what_is_the_configurations_again(s: Setup) -> None:
    ids = s.layout.ids()
    s.arrange(s.layout, ["rule_list", *[i for i in ids if i != "rule_list"]], ["frequency"])
    layout, _ = s.arrange(
        s.layout, ids, [i for i in ids if i not in {"ip", "rule_list", "frequency"}]
    )

    assert s.store.all() == {}
    assert layout.stored is False


def test_refuses_an_order_with_an_error_storing_nothing(s: Setup) -> None:
    order = ["frequency", *[i for i in s.layout.ids() if i != "frequency"]]

    with pytest.raises(PipelineRefused) as raised:
        s.arrange(s.layout, order, [])

    assert raised.value.findings[0].problem is OrderProblem.ALLOW_AFTER_FILTER
    assert "allow_after_filter (ip)" in str(raised.value)
    assert s.store.all() == {}


def test_refuses_an_order_that_does_not_name_every_stage_once(s: Setup) -> None:
    with pytest.raises(ValueError, match="every stage"):
        s.arrange(s.layout, ["ip"], [])
