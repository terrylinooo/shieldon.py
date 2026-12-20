"""PipelineTrialTest.php: the dry run of the pipeline for a sample request."""

from datetime import UTC, datetime

import pytest
from tests.fakes.pipelines import Pipelines

from shieldon.components.component_stage import ComponentStage
from shieldon.enums.action import Action
from shieldon.enums.component_action import ComponentAction
from shieldon.enums.reason import Reason
from shieldon.enums.trial_outcome import TrialOutcome
from shieldon.honeypot.trap import Trap
from shieldon.honeypot.trap_set import TrapSet
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.rules.user_agent_rule import UserAgentRule
from shieldon.inspection.stage import Stage
from shieldon.inspection.visitor import Visitor
from shieldon.pipeline.pipeline_entry import PipelineEntry
from shieldon.pipeline.pipeline_trial import PipelineTrial
from shieldon.pipeline.trial_step import TrialStep


class Builder:
    """Builds the stages the trial may run, and keeps the ids it built."""

    def __init__(self) -> None:
        self.built: list[str] = []

    def __call__(self, entry: PipelineEntry) -> Stage:
        self.built.append(entry.id())

        if entry.component is not None:
            return ComponentStage(entry.component)
        if entry.stage_class is IpRule:
            return IpRule(deny=["203.0.113.0/24"])
        return UserAgentRule(["curl"])


@pytest.fixture
def builder() -> Builder:
    return Builder()


@pytest.fixture
def trial(builder: Builder) -> PipelineTrial:
    return PipelineTrial(builder)


def outcomes(steps: list[TrialStep]) -> dict[str, str]:
    return {step.stage: step.outcome.value for step in steps}


def test_runs_only_the_stages_checked_in_memory_and_says_which_decided(
    trial: PipelineTrial, builder: Builder
) -> None:
    layout = Pipelines.layout(
        [IpRule, RuleListRule, UserAgentRule, FrequencyFilter], [Pipelines.component(1)]
    )
    layout = layout.rearranged(
        layout.ids(),
        ["honeypot", "probes", "rdns", "cookie", "referer", "multi_session", "session_limit"],
    )

    result = trial.run(layout, Visitor("198.51.100.7", "curl/8.0", path="/admin/users"))

    assert result["verdict"].action is Action.DENY
    assert result["verdict"].reason is Reason.USER_AGENT_DENIED
    assert result["stage"] == "user_agent"
    assert result["skipped"] == ["rule_list", "trusted_bots"]
    assert outcomes(result["steps"]) == {
        "ip": "passed",
        "rule_list": "skipped",
        "trusted_bots": "skipped",
        "honeypot": "off",
        "probes": "off",
        "user_agent": "decided",
        "header": "not_reached",
        "rdns": "off",
        "component:1": "not_reached",
        "frequency": "not_reached",
        "cookie": "off",
        "referer": "off",
        "multi_session": "off",
        "session_limit": "off",
    }
    assert builder.built == ["ip", "user_agent"]


def test_lets_a_request_every_stage_passes_through(trial: PipelineTrial) -> None:
    layout = Pipelines.layout([IpRule], [Pipelines.component(2, ComponentAction.ALLOW)])

    result = trial.run(layout, Visitor("198.51.100.7", "Mozilla/5.0", path="/"))

    assert result["verdict"].is_allowed()
    assert result["verdict"].undecided
    assert result["verdict"].reason is None
    assert result["stage"] is None
    assert outcomes(result["steps"])["component:2"] == TrialOutcome.OFF.value


def test_shows_a_component_deciding_with_its_name(trial: PipelineTrial) -> None:
    component = Pipelines.component(5, ComponentAction.CHALLENGE, "Admin area")
    layout = Pipelines.layout([], [component], order=["component:5"], enabled=["component:5"])

    result = trial.run(layout, Visitor("198.51.100.7", path="/admin"))
    decided = [step for step in result["steps"] if step.verdict is not None]

    assert result["stage"] == "component:5"
    assert result["verdict"].action is Action.CHALLENGE
    assert result["verdict"].detail == "Admin area"
    assert decided[0].verdict is not None
    assert decided[0].verdict.reason is Reason.CUSTOM_RULE


def test_runs_the_honeypot_checked_in_memory_and_says_the_ban_it_would_ask_for_unstored() -> None:
    traps = TrapSet(
        [Trap("/checkout/paypal/capture/b81d04f6a2", "paypal", "checkoutPaypalCapture")],
        datetime(2026, 12, 13, 8, tzinfo=UTC),
    )

    def build(entry: PipelineEntry) -> Stage:
        return HoneypotRule(traps, 3600) if entry.id() == "honeypot" else IpRule()

    trial = PipelineTrial(build)
    layout = Pipelines.layout([IpRule, HoneypotRule])

    result = trial.run(
        layout, Visitor("198.51.100.7", "curl/8.0", path="/checkout/paypal/capture/b81d04f6a2")
    )

    # The trial has no rule store to write to: the ban is only described.
    assert result["stage"] == "honeypot"
    assert result["verdict"].reason is Reason.HONEYPOT
    assert result["verdict"].ban is not None
    assert result["verdict"].ban.seconds == 3600
    assert outcomes(result["steps"])["honeypot"] == "decided"
