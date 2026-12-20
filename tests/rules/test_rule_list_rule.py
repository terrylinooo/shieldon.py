import builtins
from datetime import datetime, timedelta

import pytest

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.rule_repository import RuleRepository
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.enums.rule_type import RuleType
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.rules.escalation import Escalation
from shieldon.rules.rule import Rule
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository

VISITOR = Visitor("192.0.2.1")


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock(1_700_000_000)


@pytest.fixture
def rules(clock: FrozenClock) -> InMemoryRuleRepository:
    return InMemoryRuleRepository(clock)


@pytest.fixture
def stage(rules: InMemoryRuleRepository, clock: FrozenClock) -> RuleListRule:
    return RuleListRule(rules, clock, Escalation(attempts=3, within=5, reset_after=1800))


def later(clock: FrozenClock, seconds: int) -> datetime:
    return clock.now() + timedelta(seconds=seconds)


def verdict_of(stage: RuleListRule, visitor: Visitor = VISITOR) -> Verdict:
    verdict = stage.inspect(visitor)
    assert verdict is not None
    return verdict


def test_passes_a_visitor_without_a_rule_on(stage: RuleListRule) -> None:
    assert stage.inspect(VISITOR) is None


def test_allows_a_visitor_with_an_allow_rule(
    stage: RuleListRule, rules: InMemoryRuleRepository, clock: FrozenClock
) -> None:
    rules.save(Rule.allow("192.0.2.1", clock.now()))
    verdict = verdict_of(stage)

    assert verdict.action is Action.ALLOW
    assert verdict.reason is Reason.IP_ALLOWED
    assert verdict.detail == "rule list"


def test_denies_a_banned_visitor_with_the_time_left_when_the_ban_expires(
    stage: RuleListRule, rules: InMemoryRuleRepository, clock: FrozenClock
) -> None:
    rules.save(Rule.deny("192.0.2.1", Reason.MANUAL_BAN, clock.now(), later(clock, 600)))
    verdict = verdict_of(stage)

    assert verdict.action is Action.DENY
    assert verdict.reason is Reason.MANUAL_BAN
    assert verdict.context == {"retry_after": 600, "stored_rule": "deny"}
    assert list(verdict.context) == ["retry_after", "stored_rule"]

    rules.save(Rule.deny("192.0.2.1", Reason.MANUAL_BAN, clock.now()))

    assert verdict_of(stage).context == {"stored_rule": "deny"}


def test_matches_the_visitor_by_canonical_address(
    stage: RuleListRule, rules: InMemoryRuleRepository, clock: FrozenClock
) -> None:
    rules.save(Rule.deny("2001:db8::1", Reason.MANUAL_BAN, clock.now()))

    assert verdict_of(stage, Visitor("2001:DB8:0::1")).action is Action.DENY


def test_challenges_a_temporarily_banned_visitor_for_the_stored_reason(
    stage: RuleListRule, rules: InMemoryRuleRepository, clock: FrozenClock
) -> None:
    rules.save(
        Rule.temporary_deny("192.0.2.1", Reason.MINUTELY_LIMIT, clock.now(), later(clock, 3600))
    )
    clock.advance(100)
    verdict = verdict_of(stage)

    assert verdict.action is Action.CHALLENGE
    assert verdict.reason is Reason.MINUTELY_LIMIT
    assert verdict.context == {"retry_after": 3500, "stored_rule": "temporary_deny"}


def test_ignores_an_expired_rule(
    stage: RuleListRule, rules: InMemoryRuleRepository, clock: FrozenClock
) -> None:
    rules.save(
        Rule.temporary_deny("192.0.2.1", Reason.MINUTELY_LIMIT, clock.now(), later(clock, 60))
    )
    clock.advance(60)

    assert stage.inspect(VISITOR) is None


def test_escalates_a_temporary_ban_to_a_permanent_one_after_rapid_attempts(
    stage: RuleListRule, rules: InMemoryRuleRepository, clock: FrozenClock
) -> None:
    rules.save(
        Rule.temporary_deny("192.0.2.1", Reason.MINUTELY_LIMIT, clock.now(), later(clock, 3600))
    )

    assert verdict_of(stage).action is Action.CHALLENGE

    clock.advance(5)
    assert verdict_of(stage).action is Action.CHALLENGE

    clock.advance(5)
    verdict = verdict_of(stage)
    stored = rules.find("192.0.2.1")

    assert verdict.action is Action.DENY
    assert verdict.reason is Reason.MINUTELY_LIMIT
    assert verdict.detail == "rule list, escalated after 3 attempts"
    assert verdict.context == {"stored_rule": "deny", "escalated_after": 3}
    assert stored is not None
    assert stored.type is RuleType.DENY
    assert stored.expires_at is None
    assert stored.attempts == 0
    assert stored.last_attempt_at == clock.now()

    # A day later the ban still holds; the temporary one would have expired.
    clock.advance(86400)
    assert verdict_of(stage).action is Action.DENY


def test_does_not_escalate_a_visitor_who_waits_between_attempts(
    stage: RuleListRule, rules: InMemoryRuleRepository, clock: FrozenClock
) -> None:
    rules.save(
        Rule.temporary_deny("192.0.2.1", Reason.MINUTELY_LIMIT, clock.now(), later(clock, 3600))
    )

    for _ in range(10):
        clock.advance(6)
        assert verdict_of(stage).action is Action.CHALLENGE

    stored = rules.find("192.0.2.1")
    assert stored is not None
    assert stored.attempts == 0


def test_never_escalates_without_an_escalation_policy_the_default_as_in_2x(
    rules: InMemoryRuleRepository, clock: FrozenClock
) -> None:
    stage = RuleListRule(rules, clock)
    rules.save(
        Rule.temporary_deny("192.0.2.1", Reason.MINUTELY_LIMIT, clock.now(), later(clock, 3600))
    )

    for _ in range(20):
        assert verdict_of(stage).action is Action.CHALLENGE

    stored = rules.find("192.0.2.1")
    assert stored is not None
    assert stored.last_attempt_at is None


class RacingRules:
    """An admin allows the address between find() and the escalation."""

    def __init__(self, inner: InMemoryRuleRepository) -> None:
        self.inner = inner

    def find(self, ip: str) -> Rule | None:
        return self.inner.find(ip)

    def save(self, rule: Rule) -> None:
        self.inner.save(rule)

    def delete(self, ip: str, *types: RuleType) -> bool:
        return self.inner.delete(ip, *types)

    def record_attempt(self, ip: str, within: int, reset_after: int) -> int:
        attempts = self.inner.record_attempt(ip, within, reset_after)
        self.inner.save(Rule.allow(ip, Timestamp.at(1_700_000_000)))
        return attempts

    def escalate(self, ip: str) -> bool:
        return self.inner.escalate(ip)

    def lift(self, ip: str) -> bool:
        return self.inner.lift(ip)

    def list(
        self, type: RuleType | None = None, limit: int = 50, offset: int = 0
    ) -> builtins.list[Rule]:
        return self.inner.list(type, limit, offset)

    def count(self, type: RuleType | None = None) -> int:
        return self.inner.count(type)

    def edge_bans(self, manual: bool, limit: int, after: Rule | None = None) -> builtins.list[Rule]:
        return self.inner.edge_bans(manual, limit, after)

    def count_edge_bans(self) -> int:
        return self.inner.count_edge_bans()

    def prune(self, cutoff: datetime) -> int:
        return self.inner.prune(cutoff)


def test_leaves_a_rule_replaced_while_the_attempt_was_recorded_as_it_is(
    rules: InMemoryRuleRepository, clock: FrozenClock
) -> None:
    racing: RuleRepository = RacingRules(rules)
    stage = RuleListRule(racing, clock, Escalation(attempts=1, within=5, reset_after=1800))
    rules.save(
        Rule.temporary_deny("192.0.2.1", Reason.MINUTELY_LIMIT, clock.now(), later(clock, 3600))
    )
    assert verdict_of(stage).action is Action.CHALLENGE
    stored = rules.find("192.0.2.1")
    assert stored is not None
    assert stored.type is RuleType.ALLOW
