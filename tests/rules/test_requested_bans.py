"""RequestedBansTest.php: the bans deny verdicts ask for, stored by the Firewall."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from tests.fakes.recording_dispatcher import RecordingDispatcher

from shieldon.actions.ban_ip import BanIp
from shieldon.clock.frozen_clock import FrozenClock
from shieldon.clock.timestamp import Timestamp
from shieldon.enums.action import Action
from shieldon.enums.alert_kind import AlertKind
from shieldon.enums.reason import Reason
from shieldon.enums.rule_type import RuleType
from shieldon.events.ip_banned import IpBanned
from shieldon.events.visitor_blocked import VisitorBlocked
from shieldon.firewall import Firewall
from shieldon.honeypot.trap import Trap
from shieldon.honeypot.trap_set import TrapSet
from shieldon.inspection.ban_request import BanRequest
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.rules.trusted_bot import TrustedBot
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.rules.requested_bans import RequestedBans
from shieldon.rules.rule import Rule
from shieldon.storage.in_memory_counter_store import InMemoryCounterStore
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository

VISITOR = Visitor("192.0.2.1")
NOW = 1_700_000_000


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock(NOW)


@pytest.fixture
def rules(clock: FrozenClock) -> InMemoryRuleRepository:
    return InMemoryRuleRepository(clock)


@pytest.fixture
def bans(rules: InMemoryRuleRepository, clock: FrozenClock) -> RequestedBans:
    return RequestedBans(rules, clock)


def later(clock: FrozenClock, seconds: int) -> datetime:
    return clock.now() + timedelta(seconds=seconds)


def expiry(rule: Rule | None) -> int | None:
    assert rule is not None
    return None if rule.expires_at is None else Timestamp.of(rule.expires_at)


def test_bans_a_visitor_for_as_long_as_the_verdict_asks(
    bans: RequestedBans, rules: InMemoryRuleRepository, clock: FrozenClock
) -> None:
    verdict = Verdict.deny(Reason.HONEYPOT, "/a/b", {"limit": 3}, BanRequest.for_seconds(600))
    ban = bans.ban(VISITOR, verdict)

    assert ban is not None

    announced = bans.announce(verdict, ban)

    assert ban == Rule.deny("192.0.2.1", Reason.HONEYPOT, clock.now(), later(clock, 600))
    assert rules.find("192.0.2.1") == ban
    assert list(announced.context.items()) == [("retry_after", 600), ("limit", 3)]
    assert announced.ban is verdict.ban


def test_bans_for_good_when_the_verdict_asks_for_no_time(bans: RequestedBans) -> None:
    ban = bans.ban(VISITOR, Verdict.deny(Reason.HONEYPOT, ban=BanRequest.for_good()))

    assert ban is not None
    assert ban.type is RuleType.DENY
    assert ban.expires_at is None
    # No retry_after for a ban that never ends.
    assert bans.announce(Verdict.deny(Reason.HONEYPOT), ban).context == {}


def test_bans_for_a_hundred_years_at_most(bans: RequestedBans) -> None:
    ban = bans.ban(
        VISITOR, Verdict.deny(Reason.HONEYPOT, ban=BanRequest.for_seconds(BanIp.MAX_SECONDS))
    )

    assert expiry(ban) == NOW + BanIp.MAX_SECONDS


def test_keeps_the_expiry_to_the_second_of_a_clock_with_microseconds(
    rules: InMemoryRuleRepository,
) -> None:
    clock = FrozenClock(datetime(2026, 1, 1, 0, 0, 0, 900_000, tzinfo=UTC))
    bans = RequestedBans(rules, clock)
    rules.save(Rule.deny("192.0.2.1", Reason.HONEYPOT, clock.now(), later(clock, 600)))

    # A ban as long as the one stored keeps it, as PHP's setTimestamp() drops the fraction.
    assert bans.ban(VISITOR, Verdict.deny(Reason.HONEYPOT, ban=BanRequest.for_seconds(600))) is None


@pytest.mark.parametrize(
    "ip",
    [
        "127.0.0.1",
        "10.1.2.3",
        "172.20.0.5",
        "192.168.1.1",
        "100.64.0.9",
        "169.254.1.1",
        "::1",
        "fd00::5",
        "fe80::1",
    ],
)
def test_denies_but_never_bans_an_internal_address_where_a_proxy_sits(
    bans: RequestedBans, rules: InMemoryRuleRepository, ip: str
) -> None:
    verdict = Verdict.deny(Reason.HONEYPOT, ban=BanRequest.for_good())

    assert bans.ban(Visitor(ip), verdict) is None
    assert rules.count() == 0
    assert bans.is_internal(ip)


@pytest.mark.parametrize("ip", ["8.8.8.8", "172.32.0.1", "2001:4860::1", "203.0.113.7"])
def test_bans_a_public_address(bans: RequestedBans, ip: str) -> None:
    assert not bans.is_internal(ip)
    assert (
        bans.ban(Visitor(ip), Verdict.deny(Reason.HONEYPOT, ban=BanRequest.for_seconds(60)))
        is not None
    )


@pytest.mark.parametrize(
    "verdict",
    [
        pytest.param(Verdict.deny(Reason.IP_DENIED), id="a plain deny"),
        pytest.param(
            Verdict.challenge(Reason.HONEYPOT, None, {"ban_seconds": 60}), id="a challenge"
        ),
        pytest.param(Verdict.allow(Reason.IP_ALLOWED), id="an allow"),
        # A context key is information, never a request.
        pytest.param(
            Verdict.deny(Reason.HONEYPOT, None, {"ban_seconds": 60}),
            id="ban_seconds in the context",
        ),
        pytest.param(
            Verdict.deny(
                Reason.MANUAL_BAN,
                None,
                {RuleListRule.STORED_RULE: "deny"},
                BanRequest.for_seconds(60),
            ),
            id="a stored rule",
        ),
        # Only an administrator bans manually: a stage giving that reason would be
        # pushed to the edge first.
        pytest.param(
            Verdict.deny(Reason.MANUAL_BAN, ban=BanRequest.for_seconds(60)),
            id="a stage giving the manual ban's reason",
        ),
        pytest.param(
            Verdict(Action.DENY, ban=BanRequest.for_seconds(60)), id="a deny without a reason"
        ),
    ],
)
def test_bans_nobody_for_a_verdict_that_does_not_ask(
    bans: RequestedBans, rules: InMemoryRuleRepository, verdict: Verdict
) -> None:
    assert bans.ban(VISITOR, verdict) is None
    assert rules.count() == 0


def test_says_whether_it_would_store_the_ban_for_the_dry_run(
    bans: RequestedBans, rules: InMemoryRuleRepository
) -> None:
    verdict = Verdict.deny(Reason.HONEYPOT, ban=BanRequest.for_seconds(60))

    assert bans.asks(VISITOR, verdict)
    assert not bans.asks(Visitor("10.0.0.7"), verdict)
    assert not bans.asks(VISITOR, Verdict.deny(Reason.HONEYPOT))
    assert rules.count() == 0


def test_refuses_to_attach_a_ban_to_a_verdict_other_than_a_deny() -> None:
    with pytest.raises(ValueError, match=r"Only a deny verdict asks for a ban, not challenge\."):
        Verdict(Action.CHALLENGE, Reason.HONEYPOT, None, {}, BanRequest.for_seconds(60))


type RuleAt = Callable[[FrozenClock], Rule]


@pytest.mark.parametrize(
    "existing",
    [
        pytest.param(lambda c: Rule.allow("192.0.2.1", c.now()), id="an allow"),
        pytest.param(
            lambda c: Rule.deny("192.0.2.1", Reason.MANUAL_BAN, c.now()), id="a ban for good"
        ),
        pytest.param(
            lambda c: Rule.deny("192.0.2.1", Reason.MANUAL_BAN, c.now(), later(c, 601)),
            id="a longer ban",
        ),
        pytest.param(
            lambda c: Rule.deny("192.0.2.1", Reason.MANUAL_BAN, c.now(), later(c, 600)),
            id="as long a ban",
        ),
        # Its reason, the audit trail and its place at the edge stay.
        pytest.param(
            lambda c: Rule.deny("192.0.2.1", Reason.MANUAL_BAN, c.now(), later(c, 60)),
            id="a shorter manual ban",
        ),
        pytest.param(
            lambda c: Rule.deny("192.0.2.1", Reason.HONEYPOT, c.now()),
            id="an automatic ban for good",
        ),
    ],
)
def test_keeps_an_allow_or_a_ban_that_lasts_at_least_as_long(
    bans: RequestedBans, rules: InMemoryRuleRepository, clock: FrozenClock, existing: RuleAt
) -> None:
    rule = existing(clock)
    rules.save(rule)

    assert bans.ban(VISITOR, Verdict.deny(Reason.HONEYPOT, ban=BanRequest.for_seconds(600))) is None
    assert rules.find("192.0.2.1") == rule


@pytest.mark.parametrize(
    ("existing", "seconds"),
    [
        pytest.param(
            lambda c: Rule.temporary_deny(
                "192.0.2.1", Reason.HOURLY_LIMIT, c.now(), later(c, 7200)
            ),
            600,
            id="a temporary ban, which a CAPTCHA lifts",
        ),
        pytest.param(
            lambda c: Rule.deny("192.0.2.1", Reason.HONEYPOT, c.now(), later(c, 60)),
            600,
            id="a shorter automatic ban",
        ),
        pytest.param(
            lambda c: Rule.deny("192.0.2.1", Reason.SECONDLY_LIMIT, c.now(), later(c, 9999)),
            0,
            id="an expiring automatic ban by one for good",
        ),
    ],
)
def test_replaces_a_temporary_ban_or_a_shorter_one(
    bans: RequestedBans,
    rules: InMemoryRuleRepository,
    clock: FrozenClock,
    existing: RuleAt,
    seconds: int,
) -> None:
    rules.save(existing(clock))
    request = BanRequest.for_good() if seconds == 0 else BanRequest.for_seconds(seconds)
    ban = bans.ban(VISITOR, Verdict.deny(Reason.HONEYPOT, ban=request))

    assert ban is not None
    assert ban.reason is Reason.HONEYPOT
    assert rules.find("192.0.2.1") == ban


# -- a ban that waits for several requests -------------------------------------


@pytest.fixture
def counters(clock: FrozenClock) -> InMemoryCounterStore:
    return InMemoryCounterStore(clock)


@pytest.fixture
def counted(
    rules: InMemoryRuleRepository, clock: FrozenClock, counters: InMemoryCounterStore
) -> RequestedBans:
    return RequestedBans(rules, clock, counters)


WAITING = Verdict.deny(
    Reason.SCAN_PROBE, "/.env", ban=BanRequest.for_seconds(3600).waiting_for(3, 600)
)


def test_is_stored_at_the_third_request_of_a_window_each_denied_all_the_same(
    counted: RequestedBans, rules: InMemoryRuleRepository
) -> None:
    assert counted.ban(VISITOR, WAITING) is None
    assert counted.ban(VISITOR, WAITING) is None
    assert rules.count() == 0

    ban = counted.ban(VISITOR, WAITING)

    assert ban is not None
    assert ban.reason is Reason.SCAN_PROBE
    assert expiry(rules.find("192.0.2.1")) == NOW + 3600


def test_counts_each_address_and_each_reason_apart(
    counted: RequestedBans, rules: InMemoryRuleRepository
) -> None:
    other = Visitor("192.0.2.2")
    honeypot = Verdict.deny(Reason.HONEYPOT, ban=BanRequest.for_seconds(3600).waiting_for(3, 600))

    counted.ban(VISITOR, WAITING)
    counted.ban(VISITOR, WAITING)
    counted.ban(VISITOR, honeypot)
    counted.ban(other, WAITING)
    counted.ban(other, honeypot)

    assert rules.count() == 0
    assert counted.ban(VISITOR, WAITING) is not None
    assert rules.find("192.0.2.2") is None


def test_adds_up_the_window_before_and_starts_again_two_windows_on(
    counted: RequestedBans, clock: FrozenClock, counters: InMemoryCounterStore
) -> None:
    # The windows are aligned to the epoch: 1_700_000_000 is 200 seconds into one of 600.
    counted.ban(VISITOR, WAITING)
    counted.ban(VISITOR, WAITING)
    clock.advance(400)
    ban = counted.ban(VISITOR, WAITING)

    assert ban is not None
    assert ban.reason is Reason.SCAN_PROBE
    assert counters.get("shieldon:ban_after:scan_probe:600:2833334:192.0.2.1") == 1

    other = Visitor("192.0.2.9")
    counted.ban(other, WAITING)
    counted.ban(other, WAITING)
    clock.advance(1200)

    assert counted.ban(other, WAITING) is None


def test_asks_each_address_once_a_window_so_requests_arriving_together_store_one_ban(
    counted: RequestedBans, rules: InMemoryRuleRepository
) -> None:
    for _ in range(3):
        counted.ban(VISITOR, WAITING)

    # Lifted by hand: the address is not banned again in this window.
    rules.delete("192.0.2.1")

    assert counted.ban(VISITOR, WAITING) is None
    assert rules.count() == 0


def test_counts_an_ipv6_network_as_one_client_banning_each_address_of_it_past_the_count(
    counted: RequestedBans, rules: InMemoryRuleRepository, clock: FrozenClock
) -> None:
    def address(n: int) -> Visitor:
        return Visitor(f"2001:db8:1:2::{n}")

    assert counted.ban(address(1), WAITING) is None
    assert counted.ban(address(2), WAITING) is None
    assert (third := counted.ban(address(3), WAITING)) is not None
    assert third.ip == "2001:db8:1:2::3"
    assert (fourth := counted.ban(address(4), WAITING)) is not None
    assert fourth.ip == "2001:db8:1:2::4"
    # Another /64 counts apart.
    assert counted.ban(Visitor("2001:db8:1:3::1"), WAITING) is None

    narrow = RequestedBans(rules, clock, InMemoryCounterStore(clock), ipv6_prefix=128)

    for n in range(5, 8):
        assert narrow.ban(address(n), WAITING) is None


def test_counts_nothing_for_an_internal_address_or_a_verdict_that_asks_for_no_ban(
    counted: RequestedBans, counters: InMemoryCounterStore
) -> None:
    counted.ban(Visitor("10.0.0.7"), WAITING)
    counted.ban(VISITOR, Verdict.deny(Reason.SCAN_PROBE))

    assert counters.get("shieldon:ban_after:scan_probe:600:2833333:10.0.0.7") == 0
    assert counters.get("shieldon:ban_after:scan_probe:600:2833333:192.0.2.1") == 0


def test_is_stored_at_the_first_request_without_a_counter_store(bans: RequestedBans) -> None:
    ban = bans.ban(VISITOR, WAITING)

    assert ban is not None
    assert ban.reason is Reason.SCAN_PROBE


def test_counts_nothing_for_a_ban_at_the_first_request(
    counted: RequestedBans, counters: InMemoryCounterStore
) -> None:
    verdict = Verdict.deny(Reason.SCAN_PROBE, ban=BanRequest.for_seconds(60))

    assert counted.ban(VISITOR, verdict) is not None
    assert counters.get("shieldon:ban_after:scan_probe:600:2833333:192.0.2.1") == 0


# -- through the firewall --------------------------------------------------------

TRAP_PATH = "/checkout/paypal/capture/b81d04f6a2"


def firewall(
    events: RecordingDispatcher,
    rules: InMemoryRuleRepository,
    clock: FrozenClock,
    bans: RequestedBans | None,
) -> Firewall:
    traps = TrapSet(
        [Trap(TRAP_PATH, "paypal", "checkoutPaypalCapture")],
        datetime(2026, 12, 13, 8, tzinfo=UTC),
    )

    return Firewall(
        InspectionPipeline(
            [
                IpRule(allow=["198.51.100.0/24"]),
                RuleListRule(rules, clock),
                HoneypotRule(traps, 3600, TrustedBot.defaults()),
            ]
        ),
        events,
        clock=clock,
        requested_bans=bans,
    )


def trap(ip: str, user_agent: str = "curl/8.5") -> Visitor:
    return Visitor(ip, user_agent, path=TRAP_PATH)


def kinds(events: RecordingDispatcher) -> list[type]:
    return [type(event) for event in events.events]


def test_bans_a_client_that_requests_a_trap_announces_it_and_denies_it_from_then_on(
    bans: RequestedBans, rules: InMemoryRuleRepository, clock: FrozenClock
) -> None:
    events = RecordingDispatcher()
    wall = firewall(events, rules, clock, bans)
    verdict = wall.inspect(trap("203.0.113.7"))
    banned = events.events[0]

    assert verdict.action is Action.DENY
    assert verdict.reason is Reason.HONEYPOT
    assert verdict.visible_context() == {"retry_after": 3600}
    assert (rule := rules.find("203.0.113.7")) is not None
    assert rule.reason is Reason.HONEYPOT
    assert kinds(events) == [IpBanned, VisitorBlocked]
    assert isinstance(banned, IpBanned)
    assert not banned.manual
    assert AlertKind.from_event(banned) is AlertKind.HONEYPOT_BAN

    # Any page now: the stored ban denies it, and stores nothing more.
    clock.advance(60)
    following = wall.inspect(Visitor("203.0.113.7", path="/"))

    assert following.action is Action.DENY
    assert following.reason is Reason.HONEYPOT
    assert following.visible_context() == {"retry_after": 3540}
    assert kinds(events) == [IpBanned, VisitorBlocked, VisitorBlocked]


def test_lets_an_allowed_address_through_a_trap_banning_nothing(
    bans: RequestedBans, rules: InMemoryRuleRepository, clock: FrozenClock
) -> None:
    events = RecordingDispatcher()
    wall = firewall(events, rules, clock, bans)
    rules.save(Rule.allow("203.0.113.8", clock.now()))

    assert wall.inspect(trap("198.51.100.20")).is_allowed()
    assert wall.inspect(trap("203.0.113.8")).is_allowed()
    assert rules.count() == 1
    assert events.events == []


def test_bans_a_claimed_crawler_on_a_trap_for_10_minutes(
    bans: RequestedBans, rules: InMemoryRuleRepository, clock: FrozenClock
) -> None:
    wall = firewall(RecordingDispatcher(), rules, clock, bans)
    verdict = wall.inspect(trap("66.249.66.1", "Mozilla/5.0 (compatible; Googlebot/2.1)"))

    assert verdict.action is Action.DENY
    assert verdict.visible_context() == {"retry_after": 600}
    assert expiry(rules.find("66.249.66.1")) == 1_700_000_600


def test_denies_an_image_another_site_embeds_without_banning_its_visitor(
    bans: RequestedBans, rules: InMemoryRuleRepository, clock: FrozenClock
) -> None:
    events = RecordingDispatcher()
    wall = firewall(events, rules, clock, bans)
    visitor = Visitor(
        "203.0.113.7",
        "Mozilla/5.0",
        {"sec-fetch-site": "cross-site", "sec-fetch-dest": "image"},
        path=TRAP_PATH,
    )

    assert wall.inspect(visitor).action is Action.DENY
    assert rules.count() == 0
    assert kinds(events) == [VisitorBlocked]


def test_challenges_a_visitor_with_a_temporary_ban_on_a_trap_as_its_rule_says_without_a_new_ban(
    bans: RequestedBans, rules: InMemoryRuleRepository, clock: FrozenClock
) -> None:
    # The stored rules run first: the visitor sees the CAPTCHA, and the trap does not escalate it.
    wall = firewall(RecordingDispatcher(), rules, clock, bans)
    rules.save(
        Rule.temporary_deny("203.0.113.9", Reason.MINUTELY_LIMIT, clock.now(), later(clock, 600))
    )

    assert wall.inspect(trap("203.0.113.9")).action is Action.CHALLENGE
    assert (rule := rules.find("203.0.113.9")) is not None
    assert rule.type is RuleType.TEMPORARY_DENY


def test_only_denies_without_requested_bans(
    rules: InMemoryRuleRepository, clock: FrozenClock
) -> None:
    verdict = firewall(RecordingDispatcher(), rules, clock, None).inspect(trap("203.0.113.7"))

    assert verdict.action is Action.DENY
    assert verdict.visible_context() == {}
    assert rules.count() == 0
