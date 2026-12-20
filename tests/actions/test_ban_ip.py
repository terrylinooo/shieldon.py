"""BanIpTest.php: BanIp and UnbanIp."""

import sys
from dataclasses import dataclass

import pytest
from tests.fakes.recording_dispatcher import RecordingDispatcher

from shieldon.actions.ban_ip import BanIp
from shieldon.actions.unban_ip import UnbanIp
from shieldon.clock.frozen_clock import FrozenClock
from shieldon.clock.timestamp import Timestamp
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.enums.rule_type import RuleType
from shieldon.events.ip_banned import IpBanned
from shieldon.events.ip_unbanned import IpUnbanned
from shieldon.firewall import Firewall
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.visitor import Visitor
from shieldon.rules.rule import Rule
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository


@dataclass
class Setup:
    clock: FrozenClock
    rules: InMemoryRuleRepository
    events: RecordingDispatcher
    ban: BanIp
    unban: UnbanIp
    firewall: Firewall


@pytest.fixture
def s() -> Setup:
    clock = FrozenClock(1_728_000_000)
    rules = InMemoryRuleRepository(clock)
    events = RecordingDispatcher()
    firewall = Firewall(InspectionPipeline([RuleListRule(rules, clock)]), clock=clock)

    return Setup(
        clock, rules, events, BanIp(rules, clock, events), UnbanIp(rules, events), firewall
    )


def test_bans_an_address_for_good_so_the_firewall_refuses_it(s: Setup) -> None:
    rule = s.ban("2001:DB8::1")

    assert rule.ip == "2001:db8::1"
    assert rule.type is RuleType.DENY
    assert rule.reason is Reason.MANUAL_BAN
    assert rule.expires_at is None
    assert s.rules.find("2001:db8::1") == rule
    assert s.firewall.inspect(Visitor("2001:db8::1")).action is Action.DENY
    assert s.events.events == [IpBanned(rule, manual=True)]


def test_bans_an_address_for_a_while(s: Setup) -> None:
    rule = s.ban("192.0.2.1", 600)

    assert rule.expires_at == Timestamp.at(1_728_000_600)

    s.clock.advance(600)

    assert s.firewall.inspect(Visitor("192.0.2.1")).action is Action.ALLOW


def test_replaces_an_allow_rule(s: Setup) -> None:
    s.rules.save(Rule.allow("192.0.2.1", s.clock.now()))

    s.ban("192.0.2.1")
    found = s.rules.find("192.0.2.1")

    assert found is not None
    assert found.type is RuleType.DENY


@pytest.mark.parametrize(
    ("ip", "seconds"),
    [
        ("not-an-ip", None),
        ("192.0.2.0/24", None),
        ("192.0.2.1", 0),
        ("192.0.2.1", BanIp.MAX_SECONDS + 1),
        ("192.0.2.1", sys.maxsize),
    ],
)
def test_refuses_an_invalid_address_or_length(s: Setup, ip: str, seconds: int | None) -> None:
    with pytest.raises(ValueError):  # noqa: PT011 -- PHP checks the class alone
        s.ban(ip, seconds)

    assert s.rules.count() == 0


@pytest.mark.parametrize("kind", ["temporary", "permanent"])
def test_lifts_a_manual_or_automatic_ban(s: Setup, kind: str) -> None:
    now = s.clock.now()
    ban = (
        Rule.temporary_deny("192.0.2.1", Reason.MINUTELY_LIMIT, now, Timestamp.at(1_728_000_060))
        if kind == "temporary"
        else Rule.deny("192.0.2.1", Reason.MANUAL_BAN, now)
    )
    s.rules.save(ban)

    assert s.unban("192.0.2.1") == ban
    assert s.rules.find("192.0.2.1") is None
    assert s.firewall.inspect(Visitor("192.0.2.1")).action is Action.ALLOW
    assert s.events.events == [IpUnbanned(ban)]


def test_leaves_an_allow_rule_and_an_address_without_a_ban_alone(s: Setup) -> None:
    allow = Rule.allow("192.0.2.1", s.clock.now())
    s.rules.save(allow)

    assert s.unban("192.0.2.1") is None
    assert s.unban("192.0.2.2") is None
    assert s.rules.find("192.0.2.1") == allow
    assert s.events.events == []


def test_finds_the_ban_under_any_spelling_of_the_address(s: Setup) -> None:
    s.ban("2001:db8::1")

    assert s.unban("2001:0DB8:0:0::1") is not None


def test_refuses_an_invalid_address_to_unban(s: Setup) -> None:
    with pytest.raises(ValueError, match="not a valid IP address"):
        s.unban("nope")


def test_bans_and_unbans_without_a_dispatcher(s: Setup) -> None:
    BanIp(s.rules, s.clock)("192.0.2.1")

    assert UnbanIp(s.rules)("192.0.2.1") is not None
