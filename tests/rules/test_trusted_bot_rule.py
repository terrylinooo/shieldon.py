from typing import Any

import pytest
from tests.fakes.fake_resolver import FakeResolver

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.enums.stage_cost import StageCost
from shieldon.inspection.rules.trusted_bot import TrustedBot
from shieldon.inspection.rules.trusted_bot_rule import TrustedBotRule
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.storage.in_memory_counter_store import InMemoryCounterStore

GOOGLEBOT = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"


def google_resolver() -> FakeResolver:
    return FakeResolver(
        {
            "66.249.66.1": "crawl-66-249-66-1.googlebot.com",
            "2001:4860:4801:1::1": "crawl-v6.googlebot.com",
            "203.0.113.5": "crawl-66-249-66-1.googlebot.com",
            "203.0.113.6": "crawl.evilgooglebot.com",
        },
        {
            "crawl-66-249-66-1.googlebot.com": ["66.249.66.1"],
            "crawl-v6.googlebot.com": ["2001:4860:4801:1:0:0:0:1"],
            "crawl.evilgooglebot.com": ["203.0.113.6"],
        },
    )


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock(1_728_000_000)


def bot_rule(
    resolver: FakeResolver, clock: FrozenClock | None = None, **options: Any
) -> TrustedBotRule:
    """A rule with a fresh in-memory store."""
    clock = clock if clock is not None else FrozenClock(1_728_000_000)

    return TrustedBotRule(resolver, InMemoryCounterStore(clock), clock, **options)


def verdict_of(rule: TrustedBotRule, visitor: Visitor) -> Verdict:
    verdict = rule.inspect(visitor)
    assert verdict is not None
    return verdict


@pytest.mark.parametrize("ip", ["66.249.66.1", "2001:4860:4801:1::1"])
def test_allows_a_crawler_verified_by_reverse_and_forward_dns(ip: str) -> None:
    verdict = verdict_of(bot_rule(google_resolver()), Visitor(ip, GOOGLEBOT))

    assert verdict.action is Action.ALLOW
    assert verdict.reason is Reason.TRUSTED_BOT
    assert verdict.detail == "google"


def test_denies_an_impostor_whose_ptr_record_is_forged() -> None:
    # 203.0.113.5 claims a googlebot.com PTR, but that name does not resolve back.
    verdict = verdict_of(bot_rule(google_resolver()), Visitor("203.0.113.5", GOOGLEBOT))

    assert verdict.action is Action.DENY
    assert verdict.reason is Reason.FAKE_TRUSTED_BOT
    assert verdict.detail == "claims google, rDNS crawl-66-249-66-1.googlebot.com"


@pytest.mark.parametrize("ip", ["203.0.113.6", "203.0.113.7"])
def test_denies_an_impostor_under_a_look_alike_domain_or_without_ptr(ip: str) -> None:
    assert verdict_of(bot_rule(google_resolver()), Visitor(ip, GOOGLEBOT)).reason is (
        Reason.FAKE_TRUSTED_BOT
    )


def test_lets_impostors_continue_when_asked_not_to_deny_them() -> None:
    rule = bot_rule(google_resolver(), deny_impostors=False)

    assert rule.inspect(Visitor("203.0.113.7", GOOGLEBOT)) is None


def test_does_no_dns_lookup_for_visitors_that_do_not_claim_to_be_a_bot() -> None:
    resolver = google_resolver()

    assert bot_rule(resolver).inspect(Visitor("66.249.66.1", "Mozilla/5.0 Firefox/133.0")) is None
    assert resolver.lookups == []


def test_only_accepts_the_domains_of_the_bot_the_user_agent_claims() -> None:
    resolver = FakeResolver(
        {"192.0.2.1": "msnbot-1.search.msn.com"}, {"msnbot-1.search.msn.com": ["192.0.2.1"]}
    )
    bing = Visitor("192.0.2.1", "Mozilla/5.0 (compatible; bingbot/2.0)")

    assert verdict_of(bot_rule(resolver), Visitor("192.0.2.1", GOOGLEBOT)).reason is (
        Reason.FAKE_TRUSTED_BOT
    )
    assert verdict_of(bot_rule(resolver), bing).detail == "bing"


def test_accepts_custom_bots() -> None:
    resolver = FakeResolver(
        {"192.0.2.9": "a.crawler.example.org"}, {"a.crawler.example.org": ["192.0.2.9"]}
    )
    rule = bot_rule(resolver, bots=[TrustedBot("example", ["ExampleBot"], ["crawler.example.org"])])

    assert verdict_of(rule, Visitor("192.0.2.9", "ExampleBot/1.0")).detail == "example"
    assert rule.inspect(Visitor("192.0.2.9", GOOGLEBOT)) is None


def test_ships_defaults_for_the_search_engines_and_social_networks_2x_trusted() -> None:
    names = [bot.name for bot in TrustedBot.defaults()]

    assert names == ["google", "bing", "yahoo", "yandex", "facebook", "twitter"]


@pytest.mark.parametrize(
    ("make", "message"),
    [
        pytest.param(lambda: TrustedBot(" ", ["x"], ["x.com"]), "needs a name", id="blank name"),
        pytest.param(lambda: TrustedBot("x", [], ["x.com"]), "at least one", id="no user agents"),
        pytest.param(lambda: TrustedBot("x", ["x"], []), "at least one", id="no domains"),
        pytest.param(
            lambda: bot_rule(FakeResolver(), bots=[{"name": "x"}]), "must be", id="not a bot"
        ),
        pytest.param(
            lambda: bot_rule(FakeResolver(), lookups_per_client=0),
            "lookup limits",
            id="zero lookups per client",
        ),
        pytest.param(
            lambda: bot_rule(FakeResolver(), lookups_total=0),
            "lookup limits",
            id="zero lookups in total",
        ),
        pytest.param(
            lambda: bot_rule(FakeResolver(), remember_impostors=0),
            "remembered",
            id="zero memory",
        ),
        pytest.param(
            lambda: bot_rule(FakeResolver(), remember_verified=0),
            "remembered",
            id="zero memory of a verified crawler",
        ),
        pytest.param(lambda: bot_rule(FakeResolver(), ipv6_prefix=129), "prefix", id="IPv6 prefix"),
    ],
)
def test_validates_bot_definitions(make: Any, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        make()


def test_remembers_a_verified_crawler_instead_of_looking_it_up_again(clock: FrozenClock) -> None:
    resolver = google_resolver()
    rule = bot_rule(resolver, clock, lookups_per_client=1)

    for _ in range(20):
        assert verdict_of(rule, Visitor("66.249.66.1", GOOGLEBOT)).action is Action.ALLOW

    assert resolver.lookups == ["ptr 66.249.66.1", "addr crawl-66-249-66-1.googlebot.com"]

    # The memory expires, and the crawler is verified afresh.
    clock.advance(3601)
    rule.inspect(Visitor("66.249.66.1", GOOGLEBOT))

    assert len(resolver.lookups) == 4


def test_remembers_an_impostor_for_a_shorter_time(clock: FrozenClock) -> None:
    resolver = google_resolver()
    rule = bot_rule(resolver, clock, remember_impostors=60)

    for _ in range(20):
        verdict = verdict_of(rule, Visitor("203.0.113.7", GOOGLEBOT))
        assert verdict.reason is Reason.FAKE_TRUSTED_BOT

    assert verdict.detail == "claims google, not verified recently"
    assert resolver.lookups == ["ptr 203.0.113.7"]

    clock.advance(61)
    rule.inspect(Visitor("203.0.113.7", GOOGLEBOT))

    assert len(resolver.lookups) == 2


def test_remembers_each_spelling_of_an_address_as_one() -> None:
    resolver = google_resolver()
    rule = bot_rule(resolver)

    rule.inspect(Visitor("66.249.66.1", GOOGLEBOT))

    assert verdict_of(rule, Visitor("::ffff:66.249.66.1", GOOGLEBOT)).action is Action.ALLOW
    assert len(resolver.lookups) == 2


def test_does_not_let_a_verification_for_one_bot_vouch_for_another() -> None:
    resolver = google_resolver()
    rule = bot_rule(resolver)

    rule.inspect(Visitor("66.249.66.1", GOOGLEBOT))
    bing = Visitor("66.249.66.1", "Mozilla/5.0 (compatible; bingbot/2.0)")

    assert verdict_of(rule, bing).reason is Reason.FAKE_TRUSTED_BOT


def test_caps_fresh_lookups_per_ipv6_network_so_rotating_addresses_cannot_tie_up_workers(
    clock: FrozenClock,
) -> None:
    resolver = FakeResolver()
    rule = bot_rule(resolver, clock, lookups_per_client=3, lookups_total=None)

    # Every request comes from a new address in the same /64.
    verdicts = [rule.inspect(Visitor(f"2001:db8:1:2::{i:x}", GOOGLEBOT)) for i in range(1, 51)]
    first = verdicts[0]

    assert len(resolver.lookups) == 3
    # Over budget, a claim is neither verified nor denied: it goes on to the filters.
    assert all(verdict is None for verdict in verdicts[3:])
    assert first is not None
    assert first.reason is Reason.FAKE_TRUSTED_BOT

    # Another network has its own budget.
    rule.inspect(Visitor("2001:db8:1:3::1", GOOGLEBOT))
    assert len(resolver.lookups) == 4

    # The budget is per minute.
    clock.advance(60)
    rule.inspect(Visitor("2001:db8:1:2::ffff", GOOGLEBOT))
    assert len(resolver.lookups) == 5


def test_keeps_the_budget_in_the_store_so_rules_built_per_request_share_it(
    clock: FrozenClock,
) -> None:
    resolver = FakeResolver()
    store = InMemoryCounterStore(clock)

    # A rule built anew for each request; only the store is shared.
    for i in range(1, 11):
        rule = TrustedBotRule(resolver, store, clock, lookups_per_client=3, lookups_total=None)
        rule.inspect(Visitor(f"2001:db8:1:2::{i:x}", GOOGLEBOT))

    assert len(resolver.lookups) == 3


def test_caps_fresh_lookups_across_all_clients() -> None:
    resolver = FakeResolver()
    rule = bot_rule(resolver, lookups_per_client=10, lookups_total=5)

    # A /48 holds 65536 /64 networks; the total cap still holds.
    for i in range(1, 51):
        rule.inspect(Visitor(f"2001:db8:1:{i:x}::1", GOOGLEBOT))

    assert len(resolver.lookups) == 5


def test_still_serves_remembered_crawlers_when_the_budget_is_spent() -> None:
    resolver = google_resolver()
    rule = bot_rule(resolver, lookups_total=1)

    rule.inspect(Visitor("66.249.66.1", GOOGLEBOT))
    rule.inspect(Visitor("203.0.113.9", GOOGLEBOT))

    assert verdict_of(rule, Visitor("66.249.66.1", GOOGLEBOT)).action is Action.ALLOW
    assert len(resolver.lookups) == 2


def test_says_which_addresses_it_verified_recently_without_a_lookup() -> None:
    clock = FrozenClock(1_728_000_000)
    resolver = google_resolver()
    rule = bot_rule(resolver, clock, remember_verified=60)

    assert not rule.is_verified("66.249.66.1")

    rule.inspect(Visitor("66.249.66.1", GOOGLEBOT))
    rule.inspect(Visitor("2001:4860:4801:1::1", GOOGLEBOT))
    rule.inspect(Visitor("203.0.113.6", GOOGLEBOT))
    lookups = list(resolver.lookups)

    assert rule.is_verified("66.249.66.1")
    assert rule.is_verified("2001:4860:4801:0001:0:0:0:1")
    assert not rule.is_verified("203.0.113.6")
    assert not rule.is_verified("not an ip")
    assert resolver.lookups == lookups

    clock.advance(61)

    assert not rule.is_verified("66.249.66.1")


def test_keys_what_it_remembers_as_php_does() -> None:
    store = InMemoryCounterStore(FrozenClock(1_728_000_000))
    rule = TrustedBotRule(google_resolver(), store, FrozenClock(1_728_000_000))

    rule.inspect(Visitor("66.249.66.1", GOOGLEBOT))

    # substr(sha1("google\0googlebot.com\0google.com"), 0, 16)
    assert store.get("shieldon:bot:ok:905199b13b0967f9:66.249.66.1") == 1
    assert TrustedBotRule.describe().cost is StageCost.DNS
