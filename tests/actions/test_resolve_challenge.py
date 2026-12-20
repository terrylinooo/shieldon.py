"""ResolveChallengeTest.php: a challenged visitor answers the CAPTCHA."""

from dataclasses import dataclass
from datetime import timedelta

import pytest
from tests.fakes.fake_captcha import FakeCaptcha
from tests.fakes.recording_dispatcher import RecordingDispatcher

from shieldon.actions.resolve_challenge import ResolveChallenge
from shieldon.clock.frozen_clock import FrozenClock
from shieldon.enums.action import Action
from shieldon.enums.challenge_outcome import ChallengeOutcome
from shieldon.enums.reason import Reason
from shieldon.enums.rule_type import RuleType
from shieldon.events.captcha_passed import CaptchaPassed
from shieldon.firewall import Firewall
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.visitor import Visitor
from shieldon.rules.rule import Rule
from shieldon.rules.temporary_bans import TemporaryBans
from shieldon.storage.in_memory_counter_store import InMemoryCounterStore
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository

VISITOR = Visitor("192.0.2.1")


@dataclass
class Setup:
    clock: FrozenClock
    rules: InMemoryRuleRepository
    pipeline: InspectionPipeline
    firewall: Firewall
    events: RecordingDispatcher
    resolve: ResolveChallenge
    captcha: FakeCaptcha


@pytest.fixture
def setup() -> Setup:
    clock = FrozenClock(1_728_000_000)
    rules = InMemoryRuleRepository(clock)
    pipeline = InspectionPipeline(
        [
            RuleListRule(rules, clock),
            FrequencyFilter(InMemoryCounterStore(clock), clock, per_minute=2),
        ]
    )
    events = RecordingDispatcher()

    return Setup(
        clock,
        rules,
        pipeline,
        Firewall(pipeline, None, TemporaryBans(rules, clock, 3600)),
        events,
        ResolveChallenge(rules, pipeline, events),
        FakeCaptcha(),
    )


def test_lifts_the_temporary_ban_of_a_visitor_who_passes_and_lets_the_next_request_through(
    setup: Setup,
) -> None:
    verdicts = [setup.firewall.inspect(VISITOR).action for _ in range(4)]

    assert verdicts == [Action.ALLOW, Action.ALLOW, Action.CHALLENGE, Action.CHALLENGE]
    ban = setup.rules.find("192.0.2.1")
    assert ban is not None
    assert ban.type is RuleType.TEMPORARY_DENY

    outcome = setup.resolve(VISITOR, setup.captcha, {"answer": "human"})

    assert outcome is ChallengeOutcome.PASSED
    assert setup.rules.find("192.0.2.1") is None
    # Still inside the minute that tripped: the counts started over.
    assert setup.firewall.inspect(VISITOR).action is Action.ALLOW
    assert setup.firewall.inspect(VISITOR).action is Action.ALLOW
    assert setup.firewall.inspect(VISITOR).action is Action.CHALLENGE
    assert setup.events.events == [CaptchaPassed(VISITOR, ban_lifted=True)]


def test_keeps_the_ban_when_the_answer_is_wrong(setup: Setup) -> None:
    now = setup.clock.now()
    ban = Rule.temporary_deny(
        "192.0.2.1", Reason.MINUTELY_LIMIT, now, now + timedelta(seconds=3600)
    )
    setup.rules.save(ban)

    assert setup.resolve(VISITOR, setup.captcha, {"answer": "bot"}) is ChallengeOutcome.FAILED
    assert setup.rules.find("192.0.2.1") == ban
    assert setup.firewall.inspect(VISITOR).action is Action.CHALLENGE
    assert setup.events.events == []


def test_never_lifts_a_permanent_ban_and_does_not_ask_the_captcha(setup: Setup) -> None:
    ban = Rule.deny("192.0.2.1", Reason.MANUAL_BAN, setup.clock.now())
    setup.rules.save(ban)

    assert setup.resolve(VISITOR, setup.captcha, {"answer": "human"}) is ChallengeOutcome.DENIED
    assert setup.captcha.verified == 0
    assert setup.rules.find("192.0.2.1") == ban


def test_resets_the_counts_of_a_visitor_challenged_by_a_filter_alone(setup: Setup) -> None:
    firewall = Firewall(setup.pipeline)
    for _ in range(3):
        firewall.inspect(VISITOR)

    assert setup.resolve(VISITOR, setup.captcha, {"answer": "human"}) is ChallengeOutcome.PASSED
    assert firewall.inspect(VISITOR).action is Action.ALLOW
    assert setup.events.events == [CaptchaPassed(VISITOR, ban_lifted=False)]


def test_leaves_other_visitors_alone(setup: Setup) -> None:
    now = setup.clock.now()
    other = Rule.temporary_deny(
        "192.0.2.2", Reason.MINUTELY_LIMIT, now, now + timedelta(seconds=60)
    )
    setup.rules.save(other)

    setup.resolve(VISITOR, setup.captcha, {"answer": "human"})

    assert setup.rules.find("192.0.2.2") == other


def test_dispatches_nothing_without_a_dispatcher(setup: Setup) -> None:
    resolve = ResolveChallenge(setup.rules, setup.pipeline)

    assert resolve(VISITOR, setup.captcha, {"answer": "human"}) is ChallengeOutcome.PASSED
    assert setup.events.events == []
