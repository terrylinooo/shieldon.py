"""FirewallTest.php: the entry point, its pipeline, bans and events."""

from datetime import timedelta

import pytest
from tests.fakes.recording_dispatcher import RecordingDispatcher

from shieldon._version import version
from shieldon.clock.frozen_clock import FrozenClock
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.events.ban_escalated import BanEscalated
from shieldon.events.ip_banned import IpBanned
from shieldon.events.visitor_blocked import VisitorBlocked
from shieldon.firewall import Firewall
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.resettable import Resettable
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.stage import Stage
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.rules.escalation import Escalation
from shieldon.rules.rule import Rule
from shieldon.rules.temporary_bans import TemporaryBans
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository

VISITOR_IP = "203.0.113.7"


class FixedStage(Stage):
    """Returns the same verdict every time, and writes its name in a log."""

    def __init__(
        self, verdict: Verdict | None, log: list[str] | None = None, name: str = ""
    ) -> None:
        self._verdict = verdict
        self._log = log
        self._name = name

    def inspect(self, visitor: Visitor) -> Verdict | None:
        if self._log is not None:
            self._log.append(self._name)

        return self._verdict


def stage(verdict: Verdict | None, log: list[str] | None = None, name: str = "") -> Stage:
    return FixedStage(verdict, log, name)


def test_allows_a_visitor_when_no_stage_objects() -> None:
    verdict = Firewall(InspectionPipeline([stage(None), stage(None)])).inspect(Visitor(VISITOR_IP))

    assert verdict.action is Action.ALLOW


def test_stops_at_the_first_stage_that_returns_a_verdict() -> None:
    log: list[str] = []
    pipeline = InspectionPipeline(
        [
            stage(None, log, "first"),
            stage(Verdict.deny(Reason.IP_DENIED), log, "second"),
            stage(Verdict.allow(), log, "third"),
        ]
    )

    verdict = pipeline.inspect(Visitor(VISITOR_IP))

    assert verdict.action is Action.DENY
    assert verdict.reason is Reason.IP_DENIED
    assert log == ["first", "second"]


def test_lets_an_allowlist_stage_short_circuit_later_stages() -> None:
    log: list[str] = []
    pipeline = InspectionPipeline(
        [
            stage(Verdict.allow(Reason.IP_ALLOWED), log, "allowlist"),
            stage(Verdict.deny(Reason.SECONDLY_LIMIT), log, "rate"),
        ]
    )

    assert pipeline.inspect(Visitor(VISITOR_IP)).reason is Reason.IP_ALLOWED
    assert log == ["allowlist"]


def test_dispatches_visitor_blocked_only_for_blocking_verdicts() -> None:
    events = RecordingDispatcher()
    visitor = Visitor(VISITOR_IP)

    Firewall(InspectionPipeline([stage(None)]), events).inspect(visitor)
    assert events.events == []

    Firewall(InspectionPipeline([stage(Verdict.queue())]), events).inspect(visitor)
    assert len(events.events) == 1
    assert isinstance(events.events[0], VisitorBlocked)
    assert events.events[0].visitor is visitor


def test_blocks_without_dispatching_when_it_has_no_dispatcher() -> None:
    verdict = Firewall(InspectionPipeline([stage(Verdict.deny(Reason.IP_DENIED))])).inspect(
        Visitor(VISITOR_IP)
    )

    assert verdict.action is Action.DENY


def test_resets_only_the_stages_that_keep_counts() -> None:
    class Counting(Resettable, Stage):
        def __init__(self) -> None:
            self.reset_for: list[str] = []

        def inspect(self, visitor: Visitor) -> Verdict | None:
            return None

        def reset(self, visitor: Visitor) -> None:
            self.reset_for.append(visitor.ip)

    resettable = Counting()

    InspectionPipeline([stage(None), resettable]).reset(Visitor(VISITOR_IP))

    assert resettable.reset_for == [VISITOR_IP]


def test_shows_visitors_only_the_whitelisted_context_keys() -> None:
    verdict = Verdict.challenge(
        Reason.MINUTELY_LIMIT,
        "internal note",
        {"limit": 60, "period": 60, "retry_after": 42, RuleListRule.STORED_RULE: "temporary_deny"},
    )

    assert verdict.visible_context() == {"retry_after": 42}
    assert Verdict.queue(context={"position": 3, "limit": 10}).visible_context() == {"position": 3}


def test_returns_and_dispatches_the_verdict_with_the_temporary_bans_length() -> None:
    clock = FrozenClock(1_700_000_000)
    events = RecordingDispatcher()
    firewall = Firewall(
        InspectionPipeline(
            [stage(Verdict.challenge(Reason.MINUTELY_LIMIT, None, {"retry_after": 40}))]
        ),
        events,
        TemporaryBans(InMemoryRuleRepository(clock), clock, 3600),
    )

    verdict = firewall.inspect(Visitor(VISITOR_IP))
    blocked = events.events[1]

    assert verdict.visible_context() == {"retry_after": 3600}
    assert isinstance(blocked, VisitorBlocked)
    assert blocked.verdict is verdict


def test_announces_a_new_temporary_ban_then_the_blocked_visitor_with_the_time_of_the_request() -> (
    None
):
    clock = FrozenClock(1_700_000_000)
    rules = InMemoryRuleRepository(clock)
    events = RecordingDispatcher()
    visitor = Visitor(VISITOR_IP)
    firewall = Firewall(
        InspectionPipeline(
            [RuleListRule(rules, clock), stage(Verdict.challenge(Reason.MINUTELY_LIMIT))]
        ),
        events,
        TemporaryBans(rules, clock, 600),
        clock,
    )

    firewall.inspect(visitor)
    banned, blocked = events.events

    assert isinstance(banned, IpBanned)
    assert not banned.manual
    assert banned.rule == rules.find(VISITOR_IP)
    assert isinstance(blocked, VisitorBlocked)
    assert blocked.verdict.context["retry_after"] == 600
    assert blocked.occurred_at == clock.now()

    # The stored ban challenges the next request; no second ban is announced.
    firewall.inspect(visitor)

    assert len(events.events) == 3
    assert isinstance(events.events[2], VisitorBlocked)


def test_announces_a_ban_that_escalated() -> None:
    clock = FrozenClock(1_700_000_000)
    rules = InMemoryRuleRepository(clock)
    events = RecordingDispatcher()
    visitor = Visitor(VISITOR_IP)
    now = clock.now()
    rules.save(
        Rule.temporary_deny(VISITOR_IP, Reason.HOURLY_LIMIT, now, now + timedelta(seconds=600))
    )
    firewall = Firewall(
        InspectionPipeline([RuleListRule(rules, clock, Escalation(attempts=2))]),
        events,
        None,
        clock,
    )

    firewall.inspect(visitor)
    clock.advance(1)
    verdict = firewall.inspect(visitor)

    escalated = [event for event in events.events if isinstance(event, BanEscalated)]

    assert verdict.action is Action.DENY
    assert len(escalated) == 1
    assert escalated[0].visitor is visitor
    assert escalated[0].reason is Reason.HOURLY_LIMIT
    assert escalated[0].attempts == 2
    assert escalated[0].occurred_at == clock.now()
    assert verdict.visible_context() == {}


def test_announces_no_escalation_for_a_count_that_is_a_bool_as_php_is_int() -> None:
    events = RecordingDispatcher()
    verdict = Verdict.deny(Reason.HOURLY_LIMIT, None, {RuleListRule.ESCALATED: True})
    firewall = Firewall(InspectionPipeline([stage(verdict)]), events)

    firewall.inspect(Visitor(VISITOR_IP))

    assert not any(isinstance(event, BanEscalated) for event in events.events)
    assert isinstance(events.events[-1], VisitorBlocked)


def test_takes_a_second_look_with_one_stage_alone_at_an_undecided_verdict() -> None:
    # Stored and dispatched as the pipeline's is.
    log: list[str] = []
    events = RecordingDispatcher()
    firewall = Firewall(InspectionPipeline([stage(None, log, "pipeline")]), events)
    visitor = Visitor(VISITOR_IP)
    previous = firewall.inspect(visitor)

    assert previous.undecided
    assert firewall.inspect_with(stage(None, log, "again"), visitor, previous).undecided
    assert events.events == []

    verdict = firewall.inspect_with(
        stage(Verdict.deny(Reason.SCAN_PROBE), log, "again"), visitor, previous
    )

    assert verdict.reason is Reason.SCAN_PROBE
    assert log == ["pipeline", "again", "again"]
    assert len(events.events) == 1
    assert isinstance(events.events[0], VisitorBlocked)


@pytest.mark.parametrize(
    "previous",
    [
        pytest.param(Verdict.allow(), id="an allow without a reason"),
        pytest.param(Verdict.allow(Reason.IP_ALLOWED), id="an allow list"),
        pytest.param(Verdict.deny(Reason.IP_DENIED), id="a deny"),
    ],
)
def test_never_overrides_a_verdict_a_stage_gave_an_allow_without_a_reason_included(
    previous: Verdict,
) -> None:
    log: list[str] = []
    events = RecordingDispatcher()
    firewall = Firewall(InspectionPipeline([]), events)

    again = stage(Verdict.deny(Reason.SCAN_PROBE), log, "again")

    assert firewall.inspect_with(again, Visitor(VISITOR_IP), previous) is previous
    assert log == []
    assert events.events == []


def test_tells_the_pipelines_undecided_allow_from_a_stages() -> None:
    visitor = Visitor(VISITOR_IP)

    assert InspectionPipeline([stage(None)]).inspect(visitor).undecided
    assert not InspectionPipeline([stage(Verdict.allow())]).inspect(visitor).undecided
    assert Verdict.undecided_allow().with_context({"x": 1}).undecided


def test_names_the_release_of_the_package() -> None:
    assert version() == Firewall.VERSION
