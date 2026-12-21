"""TemporaryBansTest.php: challenged visitors banned for a while."""

from datetime import datetime, timedelta
from unittest.mock import create_autospec
from zoneinfo import ZoneInfo

import pytest

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.clock.timestamp import Timestamp
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.enums.rule_type import RuleType
from shieldon.firewall import Firewall
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.rules.escalation import Escalation
from shieldon.rules.rule import Rule
from shieldon.rules.temporary_bans import TemporaryBans
from shieldon.storage.in_memory_counter_store import InMemoryCounterStore
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository

VISITOR = Visitor("192.0.2.1")


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock(1_700_000_000)


@pytest.fixture
def rules(clock: FrozenClock) -> InMemoryRuleRepository:
    return InMemoryRuleRepository(clock)


@pytest.fixture
def bans(rules: InMemoryRuleRepository, clock: FrozenClock) -> TemporaryBans:
    return TemporaryBans(rules, clock, 600)


def ban_and_announce(bans: TemporaryBans, visitor: Visitor, verdict: Verdict) -> Verdict:
    """What Firewall does with a verdict: ``ban()``, then ``announce()`` a new ban."""
    ban = bans.ban(visitor, verdict)

    return verdict if ban is None else bans.announce(verdict, ban)


def test_bans_a_challenged_visitor_for_the_reason_they_were_challenged(
    bans: TemporaryBans, rules: InMemoryRuleRepository, clock: FrozenClock
) -> None:
    ban_and_announce(bans, VISITOR, Verdict.challenge(Reason.HOURLY_LIMIT))

    assert rules.find("192.0.2.1") == Rule.temporary_deny(
        "192.0.2.1", Reason.HOURLY_LIMIT, clock.now(), clock.now() + timedelta(seconds=600)
    )


class NewYorkClock:
    """A clock in a zone with daylight saving time; the Clock contract allows any aware one."""

    def now(self) -> datetime:
        # 01:30 EDT, half an hour before New York falls back to EST.
        return datetime(2026, 11, 1, 1, 30, tzinfo=ZoneInfo("America/New_York"))


def test_bans_for_elapsed_seconds_across_a_daylight_saving_change() -> None:
    clock = NewYorkClock()
    rules = InMemoryRuleRepository(clock)

    ban = TemporaryBans(rules, clock, 3600).ban(VISITOR, Verdict.challenge(Reason.HOURLY_LIMIT))

    assert ban is not None
    assert ban.expires_at is not None
    assert Timestamp.of(ban.expires_at) - Timestamp.of(clock.now()) == 3600


def test_tells_the_visitor_the_ban_lasts_longer_than_the_window_that_tripped(
    bans: TemporaryBans,
) -> None:
    verdict = ban_and_announce(
        bans,
        VISITOR,
        Verdict.challenge(Reason.MINUTELY_LIMIT, "per minute", {"limit": 60, "retry_after": 40}),
    )

    assert verdict.action is Action.CHALLENGE
    assert verdict.reason is Reason.MINUTELY_LIMIT
    assert verdict.detail == "per minute"
    assert list(verdict.context.items()) == [("retry_after", 600), ("limit", 60)]


def test_keeps_a_window_that_outlasts_the_ban(bans: TemporaryBans) -> None:
    verdict = ban_and_announce(
        bans, VISITOR, Verdict.challenge(Reason.DAILY_LIMIT, None, {"retry_after": 80_000})
    )

    assert verdict.context["retry_after"] == 80_000


def test_reads_a_window_that_is_not_a_number_as_none(bans: TemporaryBans) -> None:
    verdict = ban_and_announce(
        bans, VISITOR, Verdict.challenge(Reason.DAILY_LIMIT, None, {"retry_after": "soon"})
    )

    assert verdict.context["retry_after"] == 600


def test_reads_a_window_that_is_a_bool_as_none_as_php_is_int(bans: TemporaryBans) -> None:
    verdict = ban_and_announce(
        bans, VISITOR, Verdict.challenge(Reason.DAILY_LIMIT, None, {"retry_after": True})
    )

    assert verdict.context["retry_after"] == 600


@pytest.mark.parametrize(
    "verdict",
    [
        pytest.param(Verdict.allow(), id="allow"),
        pytest.param(Verdict.deny(Reason.IP_DENIED), id="deny"),
        pytest.param(Verdict.queue(), id="queue"),
        pytest.param(Verdict(Action.CHALLENGE), id="a challenge without a reason"),
    ],
)
def test_ignores_verdicts_that_are_not_challenges(
    bans: TemporaryBans, rules: InMemoryRuleRepository, verdict: Verdict
) -> None:
    assert ban_and_announce(bans, VISITOR, verdict) is verdict
    assert rules.count() == 0


def test_keeps_a_rule_the_visitor_already_has(
    bans: TemporaryBans, rules: InMemoryRuleRepository, clock: FrozenClock
) -> None:
    now = clock.now()
    existing = Rule(
        "192.0.2.1",
        RuleType.TEMPORARY_DENY,
        Reason.MINUTELY_LIMIT,
        now,
        now + timedelta(seconds=60),
        4,
    )
    rules.save(existing)
    clock.advance(10)

    verdict = Verdict.challenge(Reason.HOURLY_LIMIT, None, {"retry_after": 30})

    assert ban_and_announce(bans, VISITOR, verdict) is verdict
    assert rules.find("192.0.2.1") == existing


def test_does_not_look_the_visitor_up_again_when_a_stored_rule_challenged_them(
    clock: FrozenClock,
) -> None:
    rules = create_autospec(InMemoryRuleRepository, instance=True)
    bans = TemporaryBans(rules, clock, 600)

    ban_and_announce(
        bans,
        VISITOR,
        Verdict.challenge(
            Reason.MINUTELY_LIMIT,
            "rule list",
            {RuleListRule.STORED_RULE: RuleType.TEMPORARY_DENY.value},
        ),
    )

    rules.find.assert_not_called()
    rules.save.assert_not_called()


def test_replaces_an_expired_rule(
    bans: TemporaryBans, rules: InMemoryRuleRepository, clock: FrozenClock
) -> None:
    now = clock.now()
    rules.save(
        Rule.temporary_deny("192.0.2.1", Reason.MINUTELY_LIMIT, now, now + timedelta(seconds=60))
    )
    clock.advance(60)

    ban_and_announce(bans, VISITOR, Verdict.challenge(Reason.HOURLY_LIMIT))
    rule = rules.find("192.0.2.1")

    assert rule is not None
    assert rule.reason is Reason.HOURLY_LIMIT


def test_rejects_a_ban_shorter_than_a_second(
    rules: InMemoryRuleRepository, clock: FrozenClock
) -> None:
    with pytest.raises(ValueError, match="at least one second, 0 given"):
        TemporaryBans(rules, clock, 0)


def test_keeps_a_visitor_who_tripped_a_filter_challenged_then_bans_them_for_good_on_hammering(
    bans: TemporaryBans, rules: InMemoryRuleRepository, clock: FrozenClock
) -> None:
    firewall = Firewall(
        InspectionPipeline(
            [
                RuleListRule(rules, clock, Escalation(attempts=10, within=5, reset_after=1800)),
                FrequencyFilter(InMemoryCounterStore(clock), clock, per_second=2),
            ]
        ),
        temporary_bans=bans,
    )

    assert firewall.inspect(VISITOR).action is Action.ALLOW
    assert firewall.inspect(VISITOR).action is Action.ALLOW

    challenged = firewall.inspect(VISITOR)

    assert challenged.action is Action.CHALLENGE
    assert challenged.context["retry_after"] == 600
    assert (rule := rules.find("192.0.2.1")) is not None
    assert rule.type is RuleType.TEMPORARY_DENY

    # The second window has closed, but the ban keeps the challenge.
    clock.advance(1)
    again = firewall.inspect(VISITOR)

    assert again.reason is Reason.SECONDLY_LIMIT
    assert again.context["retry_after"] == 599

    for _ in range(2, 10):
        assert firewall.inspect(VISITOR).action is Action.CHALLENGE

    denied = firewall.inspect(VISITOR)

    assert denied.action is Action.DENY
    assert denied.reason is Reason.SECONDLY_LIMIT
    assert (rule := rules.find("192.0.2.1")) is not None
    assert rule.type is RuleType.DENY
