from tests.fakes.fake_resolver import FakeResolver

from shieldon.enums.reason import Reason
from shieldon.inspection.rules.rdns_rule import RdnsRule
from shieldon.inspection.visitor import Visitor


def test_does_no_lookup_when_nothing_is_configured() -> None:
    resolver = FakeResolver()

    assert RdnsRule(resolver).inspect(Visitor("192.0.2.1")) is None
    assert resolver.lookups == []


def test_denies_hostnames_under_a_listed_domain() -> None:
    resolver = FakeResolver(
        {"192.0.2.1": "node7.webcrawler.link", "192.0.2.2": "webcrawler.link.example.com"}
    )
    rule = RdnsRule(resolver, [".webcrawler.link"])
    verdict = rule.inspect(Visitor("192.0.2.1"))

    assert verdict is not None
    assert verdict.reason is Reason.RDNS_DENIED
    assert verdict.detail == "node7.webcrawler.link"
    assert rule.inspect(Visitor("192.0.2.2")) is None
    assert rule.inspect(Visitor("192.0.2.3")) is None


def test_denies_addresses_without_a_ptr_record_when_a_hostname_is_required() -> None:
    verdict = RdnsRule(FakeResolver(), require_hostname=True).inspect(Visitor("192.0.2.1"))

    assert verdict is not None
    assert verdict.detail == "no reverse DNS record"


def test_requires_forward_confirmed_reverse_dns_when_asked_to() -> None:
    resolver = FakeResolver(
        {
            "192.0.2.1": "host.example.com",
            "192.0.2.2": "spoofed.example.com",
            "2001:db8::5": "v6.example.com",
        },
        {
            "host.example.com": ["192.0.2.1"],
            "spoofed.example.com": ["198.51.100.1"],
            "v6.example.com": ["2001:db8:0:0::5"],
        },
    )
    rule = RdnsRule(resolver, require_forward_match=True)
    spoofed = rule.inspect(Visitor("192.0.2.2"))
    missing = rule.inspect(Visitor("192.0.2.3"))

    assert rule.inspect(Visitor("192.0.2.1")) is None
    assert rule.inspect(Visitor("2001:db8::5")) is None
    assert spoofed is not None
    assert spoofed.reason is Reason.RDNS_DENIED
    assert spoofed.detail == "spoofed.example.com does not resolve back"
    assert missing is not None
    assert missing.reason is Reason.RDNS_DENIED
