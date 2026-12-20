"""Interim tests for BanIp, pulled into stage 2 ahead of BanIpTest.php (which needs Firewall)."""

import pytest
from tests.fakes.recording_dispatcher import RecordingDispatcher

from shieldon.actions.ban_ip import BanIp
from shieldon.clock.frozen_clock import FrozenClock
from shieldon.clock.timestamp import Timestamp
from shieldon.enums.reason import Reason
from shieldon.enums.rule_type import RuleType
from shieldon.events.ip_banned import IpBanned
from shieldon.rules.rule import Rule
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock(1_700_000_000)


@pytest.fixture
def rules(clock: FrozenClock) -> InMemoryRuleRepository:
    return InMemoryRuleRepository(clock)


def test_bans_an_address_for_good(rules: InMemoryRuleRepository, clock: FrozenClock) -> None:
    events = RecordingDispatcher()
    rule = BanIp(rules, clock, events)("2001:DB8::1")

    assert rule == Rule.deny("2001:db8::1", Reason.MANUAL_BAN, clock.now())
    assert rules.find("2001:db8::1") == rule
    assert events.events == [IpBanned(rule, manual=True)]


def test_bans_an_address_for_a_while(rules: InMemoryRuleRepository, clock: FrozenClock) -> None:
    rule = BanIp(rules, clock)("192.0.2.1", 3600)

    assert rule.type is RuleType.DENY
    assert rule.expires_at == Timestamp.at(1_700_003_600)


def test_replaces_an_allow_rule(rules: InMemoryRuleRepository, clock: FrozenClock) -> None:
    rules.save(Rule.allow("192.0.2.1", clock.now()))
    BanIp(rules, clock)("192.0.2.1", BanIp.MAX_SECONDS)
    found = rules.find("192.0.2.1")

    assert found is not None
    assert found.type is RuleType.DENY


@pytest.mark.parametrize(("ip", "seconds"), [("192.0.2.1", 0), ("192.0.2.1", 3_153_600_001)])
def test_refuses_a_length_out_of_range(
    rules: InMemoryRuleRepository, clock: FrozenClock, ip: str, seconds: int
) -> None:
    with pytest.raises(ValueError, match=f"between 1 and 3153600000 seconds .*, {seconds} given"):
        BanIp(rules, clock)(ip, seconds)

    assert rules.count() == 0


def test_refuses_an_invalid_address(rules: InMemoryRuleRepository, clock: FrozenClock) -> None:
    with pytest.raises(ValueError, match="not a valid IP"):
        BanIp(rules, clock)("not-an-ip")
