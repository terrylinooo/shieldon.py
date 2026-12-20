"""AllowIpTest.php: AllowIp and RevokeAllow."""

import re
from dataclasses import dataclass

import pytest
from tests.fakes.recording_dispatcher import RecordingDispatcher

from shieldon.actions.allow_ip import AllowIp
from shieldon.actions.revoke_allow import RevokeAllow
from shieldon.clock.frozen_clock import FrozenClock
from shieldon.clock.timestamp import Timestamp
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.enums.rule_type import RuleType
from shieldon.events.allow_revoked import AllowRevoked
from shieldon.events.ip_allowed import IpAllowed
from shieldon.firewall import Firewall
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.visitor import Visitor
from shieldon.rules.rule import Rule
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository


@dataclass
class Setup:
    clock: FrozenClock
    rules: InMemoryRuleRepository
    events: RecordingDispatcher
    allow: AllowIp
    revoke: RevokeAllow
    firewall: Firewall


@pytest.fixture
def s() -> Setup:
    clock = FrozenClock(1_728_000_000)
    rules = InMemoryRuleRepository(clock)
    events = RecordingDispatcher()
    firewall = Firewall(
        InspectionPipeline([RuleListRule(rules, clock), IpRule(deny_all=True)]), clock=clock
    )

    return Setup(
        clock, rules, events, AllowIp(rules, clock, events), RevokeAllow(rules, events), firewall
    )


def test_allows_an_address_for_good_so_it_skips_the_later_stages(s: Setup) -> None:
    assert s.firewall.inspect(Visitor("2001:db8::1")).action is Action.DENY

    rule = s.allow("2001:DB8::1")

    assert rule.ip == "2001:db8::1"
    assert rule.type is RuleType.ALLOW
    assert rule.reason is Reason.IP_ALLOWED
    assert rule.expires_at is None
    assert s.rules.find("2001:db8::1") == rule
    assert s.firewall.inspect(Visitor("2001:db8::1")).action is Action.ALLOW
    assert s.events.events == [IpAllowed(rule)]


def test_allows_an_address_for_a_while(s: Setup) -> None:
    rule = s.allow("192.0.2.1", 600)

    assert rule.expires_at == Timestamp.at(1_728_000_600)

    s.clock.advance(600)

    assert s.firewall.inspect(Visitor("192.0.2.1")).action is Action.DENY


def test_replaces_a_ban(s: Setup) -> None:
    s.rules.save(Rule.deny("192.0.2.1", Reason.MANUAL_BAN, s.clock.now()))

    s.allow("192.0.2.1")
    found = s.rules.find("192.0.2.1")

    assert found is not None
    assert found.type is RuleType.ALLOW


@pytest.mark.parametrize(
    ("ip", "seconds", "message"),
    [
        ("example.com", None, '"example.com" is not a valid IP address.'),
        ("192.0.2.1", 0, "An allow must last between 1 and 3153600000 seconds"),
        ("192.0.2.1", AllowIp.MAX_SECONDS + 1, "leave the duration out for a permanent allow"),
    ],
)
def test_refuses_a_bad_address_or_length_without_storing_anything(
    s: Setup, ip: str, seconds: int | None, message: str
) -> None:
    with pytest.raises(ValueError, match=re.escape(message)):
        s.allow(ip, seconds)

    assert s.rules.count() == 0
    assert s.events.events == []


def test_revokes_an_allow_so_the_address_is_inspected_again(s: Setup) -> None:
    rule = s.allow("192.0.2.1")
    s.events.events.clear()

    assert s.revoke("192.0.2.1") == rule
    assert s.rules.find("192.0.2.1") is None
    assert s.firewall.inspect(Visitor("192.0.2.1")).action is Action.DENY
    assert s.events.events == [AllowRevoked(rule)]


def test_leaves_a_ban_alone_and_reports_that_there_was_no_allow(s: Setup) -> None:
    ban = Rule.deny("192.0.2.1", Reason.MANUAL_BAN, s.clock.now())
    s.rules.save(ban)

    assert s.revoke("192.0.2.1") is None
    assert s.revoke("192.0.2.2") is None
    assert s.rules.find("192.0.2.1") == ban
    assert s.events.events == []


def test_refuses_to_revoke_for_a_bad_address(s: Setup) -> None:
    with pytest.raises(ValueError, match=re.escape('"nope" is not a valid IP address.')):
        s.revoke("nope")


def test_revokes_without_a_dispatcher(s: Setup) -> None:
    AllowIp(s.rules, s.clock)("192.0.2.1")

    assert RevokeAllow(s.rules)("192.0.2.1") is not None
