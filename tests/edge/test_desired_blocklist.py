"""DesiredBlocklistTest.php: what an edge firewall should block."""

from collections.abc import Callable, Sequence
from datetime import timedelta
from ipaddress import IPv4Address

import pytest
from tests.fakes.fake_edge import FakeEdge
from tests.fakes.read_counting_rules import ReadCountingRules

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.edge.desired_blocklist import DesiredBlocklist
from shieldon.edge.edge_entry import EdgeEntry
from shieldon.edge.edge_safety import EdgeSafety
from shieldon.edge.invalid_edge_setting import InvalidEdgeSetting
from shieldon.enums.edge_exclusion import EdgeExclusion
from shieldon.enums.reason import Reason
from shieldon.enums.rule_type import RuleType
from shieldon.rules.rule import Rule
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock(1_765_000_000)


@pytest.fixture
def rules(clock: FrozenClock) -> InMemoryRuleRepository:
    return InMemoryRuleRepository(clock)


@pytest.fixture
def ban(rules: InMemoryRuleRepository, clock: FrozenClock) -> Callable[..., None]:
    def save(
        ip: str,
        seconds_ago: int,
        rule_type: RuleType = RuleType.DENY,
        expires_in: int | None = None,
    ) -> None:
        at = clock.now() - timedelta(seconds=seconds_ago)
        expires = None if expires_in is None else clock.now() + timedelta(seconds=expires_in)
        reason = Reason.IP_ALLOWED if rule_type is RuleType.ALLOW else Reason.MANUAL_BAN
        rules.save(Rule(ip, rule_type, reason, at, expires))

    return save


def cidrs(entries: Sequence[EdgeEntry]) -> list[str]:
    return [entry.cidr for entry in entries]


def test_takes_the_active_permanent_bans_most_recent_first_and_never_the_temporary_ones_or_allows(
    rules: InMemoryRuleRepository, ban: Callable[..., None]
) -> None:
    ban("1.1.1.1", 30)
    ban("2.2.2.2", 10)
    ban("3.3.3.3", 20, RuleType.TEMPORARY_DENY, 600)
    ban("4.4.4.4", 5, RuleType.ALLOW)
    ban("5.5.5.5", 1, RuleType.DENY, 600)
    ban("6.6.6.6", 40, RuleType.DENY, 600)

    desired = DesiredBlocklist(rules).for_edge(FakeEdge())

    assert cidrs(desired.entries) == ["5.5.5.5/32", "2.2.2.2/32", "1.1.1.1/32", "6.6.6.6/32"]
    assert desired.entries[0].reason is Reason.MANUAL_BAN
    assert desired.excluded == {}
    assert desired.over_cap == 0


def test_leaves_out_reserved_never_block_allowed_and_trusted_bot_addresses_and_counts_them(
    rules: InMemoryRuleRepository, ban: Callable[..., None]
) -> None:
    addresses = [
        "10.0.0.1",
        "192.168.1.1",
        "127.0.0.1",
        "::1",
        "fe80::1",
        "2001:db8::1",
        "8.8.8.8",
        "66.249.66.1",
        "9.9.9.9",
        "1.1.1.1",
        "2606:4700::1111",
    ]
    for i, ip in enumerate(addresses):
        ban(ip, i + 1)

    safety = EdgeSafety(
        never_block=["8.8.8.8", "2606:4700::/32"],
        allowed=["9.9.9.0/24"],
        is_trusted_bot=lambda ip: ip == "66.249.66.1",
    )
    desired = DesiredBlocklist(rules, safety).for_edge(FakeEdge())

    assert cidrs(desired.entries) == ["1.1.1.1/32"]
    assert list(desired.excluded.items()) == [
        (EdgeExclusion.RESERVED.value, 6),
        (EdgeExclusion.NEVER_BLOCK.value, 2),
        (EdgeExclusion.TRUSTED_BOT.value, 1),
        (EdgeExclusion.ALLOWED.value, 1),
    ]


def test_keeps_the_most_recent_bans_up_to_the_cap_and_counts_the_rest(
    rules: InMemoryRuleRepository, ban: Callable[..., None]
) -> None:
    for i in range(1, 8):
        ban(f"1.1.1.{i}", 100 - i)

    desired = DesiredBlocklist(rules, max_entries=3).for_edge(FakeEdge())

    assert cidrs(desired.entries) == ["1.1.1.7/32", "1.1.1.6/32", "1.1.1.5/32"]
    assert desired.over_cap == 4


def test_leaves_out_bans_a_stage_asked_for_with_an_expiry_and_puts_the_manual_bans_first(
    rules: InMemoryRuleRepository, ban: Callable[..., None], clock: FrozenClock
) -> None:
    now = clock.now()

    def automatic(
        ip: str, seconds_ago: int, expires_in: int | None, reason: Reason = Reason.HONEYPOT
    ) -> None:
        expires = None if expires_in is None else now + timedelta(seconds=expires_in)
        rules.save(Rule.deny(ip, reason, now - timedelta(seconds=seconds_ago), expires))

    ban("1.1.1.1", 50)
    ban("1.1.1.2", 40, RuleType.DENY, 600)
    automatic("2.2.2.1", 1, 86400)
    automatic("2.2.2.2", 2, None)
    automatic("2.2.2.3", 3, None, Reason.SECONDLY_LIMIT)
    automatic("2.2.2.4", 4, 600, Reason.SECONDLY_LIMIT)

    every = DesiredBlocklist(rules).for_edge(FakeEdge())
    capped = DesiredBlocklist(rules, max_entries=3).for_edge(FakeEdge())
    day = timedelta(days=1)

    # Newer automatic bans never push the manual ones out.
    assert cidrs(every.entries) == ["1.1.1.2/32", "1.1.1.1/32", "2.2.2.2/32", "2.2.2.3/32"]
    assert cidrs(capped.entries) == ["1.1.1.2/32", "1.1.1.1/32", "2.2.2.2/32"]
    # Of the bans pushed: the expiring automatic ones are never counted.
    assert capped.over_cap == 1
    assert not DesiredBlocklist.pushes(Rule.deny("2.2.2.1", Reason.HONEYPOT, now, now + day))
    assert DesiredBlocklist.pushes(Rule.deny("2.2.2.1", Reason.HONEYPOT, now))
    assert DesiredBlocklist.pushes(Rule.deny("2.2.2.1", Reason.MANUAL_BAN, now, now + day))
    assert not DesiredBlocklist.pushes(
        Rule.temporary_deny("2.2.2.1", Reason.SECONDLY_LIMIT, now, now + day)
    )


def test_stops_at_the_cap_among_the_manual_bans(
    rules: InMemoryRuleRepository, ban: Callable[..., None], clock: FrozenClock
) -> None:
    for i in range(1, 5):
        ban(f"1.1.1.{i}", 100 - i)

    rules.save(Rule.deny("2.2.2.2", Reason.HONEYPOT, clock.now()))
    desired = DesiredBlocklist(rules, max_entries=2).for_edge(FakeEdge())

    assert cidrs(desired.entries) == ["1.1.1.4/32", "1.1.1.3/32"]
    assert desired.over_cap == 3


def test_reads_every_page_of_rules(rules: InMemoryRuleRepository, ban: Callable[..., None]) -> None:
    for i in range(1, DesiredBlocklist.PAGE + 21):
        ban(str(IPv4Address(0x01020000 + i)), i)

    desired = DesiredBlocklist(rules, max_entries=10_000).for_edge(FakeEdge())

    assert len(desired.entries) == DesiredBlocklist.PAGE + 20
    assert desired.entries[0].cidr == "1.2.0.1/32"
    assert desired.over_cap == 0


def test_takes_the_bans_in_the_providers_form_merging_them_and_checking_the_widened_range_again(
    rules: InMemoryRuleRepository, ban: Callable[..., None]
) -> None:
    ban("2606:4700:10::1", 1)
    ban("2606:4700:10::2", 2)
    ban("2a00:1450:4001::5", 3)
    ban("1.1.1.1", 4)
    ban("1.1.1.2", 5)

    # A provider that holds IPv6 bans as /64 and refuses IPv4 1.1.1.2.
    def normalize(entry: EdgeEntry) -> EdgeEntry | None:
        if entry.cidr == "1.1.1.2/32":
            return None
        if entry.family.value == "ipv6":
            return EdgeEntry(entry.notation() + "/64", entry.reason, entry.since)
        return entry

    safety = EdgeSafety(never_block=["2a00:1450:4001::10"])
    desired = DesiredBlocklist(rules, safety).for_edge(FakeEdge(normalize=normalize))

    assert cidrs(desired.entries) == ["2606:4700:10::/64", "1.1.1.1/32"]
    assert desired.excluded == {
        EdgeExclusion.NEVER_BLOCK.value: 1,
        EdgeExclusion.UNSUPPORTED.value: 1,
    }


def test_lets_a_failing_repository_or_safety_check_through_so_nothing_is_pushed(
    rules: InMemoryRuleRepository, ban: Callable[..., None]
) -> None:
    ban("1.1.1.1", 1)

    def down(ip: str) -> bool:
        raise RuntimeError("store down")

    with pytest.raises(RuntimeError, match="store down"):
        DesiredBlocklist(rules, EdgeSafety(is_trusted_bot=down)).for_edge(FakeEdge())


def test_refuses_a_cap_below_one(rules: InMemoryRuleRepository) -> None:
    with pytest.raises(InvalidEdgeSetting) as raised:
        DesiredBlocklist(rules, max_entries=0)

    assert raised.value.key == "max_entries"
    assert str(raised.value) == "max_entries must be at least 1, 0 given."


def test_reads_only_the_bans_it_pushes_however_many_expiring_automatic_bans_there_are(
    rules: InMemoryRuleRepository, ban: Callable[..., None], clock: FrozenClock
) -> None:
    for i in range(1, 3 * DesiredBlocklist.PAGE + 1):
        rules.save(
            Rule.deny(
                str(IPv4Address(0x0A000000 + i)),
                Reason.HONEYPOT,
                clock.now(),
                clock.now() + timedelta(days=1),
            )
        )

    ban("1.1.1.1", 5)
    reads = ReadCountingRules(rules)
    desired = DesiredBlocklist(reads).for_edge(FakeEdge())

    assert cidrs(desired.entries) == ["1.1.1.1/32"]
    assert reads.read == 1
    assert reads.listed == 0


@pytest.mark.parametrize(
    ("never_block", "allowed", "key", "message"),
    [
        pytest.param(
            ["1.2.3"],
            [],
            "never_block",
            'Every entry of never_block must be an IP address or CIDR range, "1.2.3" given.',
            id="typo",
        ),
        pytest.param(
            [],
            [42],
            "allowed",
            "Every entry of allowed must be an IP address or CIDR range, int given.",
            id="not a string",
        ),
    ],
)
def test_refuses_never_block_and_allowed_entries_that_are_not_addresses(
    never_block: list[object], allowed: list[object], key: str, message: str
) -> None:
    with pytest.raises(InvalidEdgeSetting) as raised:
        EdgeSafety(never_block, allowed)

    assert raised.value.key == key
    assert str(raised.value) == message


def test_asks_about_trusted_bots_only_for_single_addresses() -> None:
    asked: list[str] = []

    def is_trusted_bot(ip: str) -> bool:
        asked.append(ip)
        return False

    safety = EdgeSafety(is_trusted_bot=is_trusted_bot)

    assert safety.exclusion(EdgeEntry("8.8.8.0/24")) is None
    assert safety.exclusion(EdgeEntry("8.8.8.8")) is None
    assert safety.exclusion(EdgeEntry("100.64.0.0/9")) is EdgeExclusion.RESERVED
    assert asked == ["8.8.8.8"]
