import socket
from collections.abc import Iterable

import pytest
from tests.fakes.fake_resolver import FakeResolver

from shieldon.dns.forward_confirmation import ForwardConfirmation
from shieldon.dns.system_resolver import SystemResolver


def test_returns_nothing_for_input_that_is_not_an_address_or_hostname_without_a_lookup() -> None:
    def never(_: str) -> None:
        raise AssertionError

    resolver = SystemResolver(reverse=never, forward=never)

    assert resolver.hostname("not-an-ip") is None
    assert resolver.hostname("") is None
    assert resolver.hostname("192.0.2.1/24") is None
    assert resolver.addresses("") == []
    assert resolver.addresses("192.0.2.1") == []
    assert resolver.addresses("2001:db8::1") == []
    assert resolver.addresses("bad host name") == []
    assert resolver.addresses("-leading-dash.example.com") == []


def test_normalizes_the_hostname_a_ptr_lookup_finds() -> None:
    asked: list[str] = []

    def reverse(ip: str) -> str:
        asked.append(ip)
        return "Crawl-66-249-66-1.GoogleBot.com."

    resolver = SystemResolver(reverse=reverse)

    assert resolver.hostname("66.249.66.1") == "crawl-66-249-66-1.googlebot.com"
    assert resolver.hostname("::FFFF:66.249.66.1") == "crawl-66-249-66-1.googlebot.com"
    assert resolver.hostname("2001:DB8:0::1") == "crawl-66-249-66-1.googlebot.com"
    assert asked == ["66.249.66.1", "66.249.66.1", "2001:db8::1"]


@pytest.mark.parametrize(
    "answer",
    [
        pytest.param(None, id="failed"),
        pytest.param("echo", id="no PTR record"),
        pytest.param("198.51.100.7", id="an address"),
        pytest.param("bad host name", id="not a hostname"),
        pytest.param("", id="empty"),
    ],
)
def test_finds_no_hostname_when_the_ptr_lookup_fails_echoes_the_address_or_answers_garbage(
    answer: str | None,
) -> None:
    resolver = SystemResolver(reverse=lambda ip: ip if answer == "echo" else answer)

    assert resolver.hostname("192.0.2.1") is None


def test_keeps_the_valid_distinct_addresses_of_the_a_and_aaaa_records() -> None:
    asked: list[str] = []

    def forward(hostname: str) -> Iterable[object]:
        asked.append(hostname)
        return ["192.0.2.1", "192.0.2.1", "2001:db8::1", "not-an-ip", 42, None]

    resolver = SystemResolver(forward=forward)

    assert resolver.addresses("Host.Example.COM.") == ["192.0.2.1", "2001:db8::1"]
    assert asked == ["host.example.com"]


def test_finds_no_addresses_when_the_forward_lookup_fails() -> None:
    resolver = SystemResolver(forward=lambda hostname: None)

    assert resolver.addresses("host.example.com") == []


@pytest.mark.parametrize(
    "error",
    [socket.herror("not found"), socket.gaierror("no such name"), TimeoutError(), UnicodeError()],
)
def test_keeps_lookup_failures_away_from_the_caller(error: Exception) -> None:
    def fail(_: str) -> None:
        raise error

    resolver = SystemResolver(reverse=fail, forward=fail)

    assert resolver.hostname("192.0.2.1") is None
    assert resolver.addresses("host.example.com") == []


def test_asks_the_operating_system_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    def gethostbyaddr(ip: str) -> tuple[str, list[str], list[str]]:
        assert ip == "192.0.2.1"
        return "host.example.com.", [], [ip]

    def getaddrinfo(
        host: str, port: None, proto: int
    ) -> list[tuple[int, int, int, str, tuple[object, ...]]]:
        assert (host, port, proto) == ("host.example.com", None, socket.IPPROTO_TCP)
        return [
            (socket.AF_INET, socket.SOCK_STREAM, proto, "", ("192.0.2.1", 0)),
            (socket.AF_INET6, socket.SOCK_STREAM, proto, "", ("2001:db8::1", 0, 0, 0)),
            (socket.AF_UNIX, socket.SOCK_STREAM, proto, "", ("socket-path",)),
        ]

    monkeypatch.setattr(socket, "gethostbyaddr", gethostbyaddr)
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    resolver = SystemResolver()

    assert resolver.hostname("192.0.2.1") == "host.example.com"
    assert resolver.addresses("host.example.com") == ["192.0.2.1", "2001:db8::1"]


@pytest.mark.parametrize(
    ("hostname", "valid"),
    [
        ("example.com", True),
        ("example.com.", True),
        ("a", True),
        ("example.com-", False),  # a "-" that ends the string
        ("example.com-.", False),  # the trailing dot is dropped first, leaving "-" last
        ("a.b-", False),
        ("foo-", False),
        ("a-b", True),
        ("a" * 63 + ".com", True),
        ("a" * 64 + ".com", False),
        ("a." * 126 + "a", True),
        ("a." * 126 + "ab", False),
        ("exa_mple.com", False),
        ("example..com", False),
        ("example-.com", False),
        ("example.-com", False),
        (".example.com", False),
        ("exämple.com", False),
    ],
)
def test_takes_hostnames_as_php_filter_var_does(hostname: str, valid: bool) -> None:
    resolver = SystemResolver(forward=lambda name: ["192.0.2.1"])

    assert (resolver.addresses(hostname) == ["192.0.2.1"]) is valid


@pytest.mark.parametrize(
    ("ptr", "found"),
    [
        ("foo-.", "foo-"),  # PHP checks the end of the string, not of the label
        ("example.com-.", "example.com-"),
        ("foo-", None),
        ("example.com-", None),
    ],
)
def test_checks_a_reverse_answer_before_dropping_its_trailing_dot(
    ptr: str, found: str | None
) -> None:
    resolver = SystemResolver(reverse=lambda ip: ptr)

    assert resolver.hostname("192.0.2.1") == found


def test_confirms_a_hostname_that_points_back() -> None:
    resolver = FakeResolver(addresses={"host.example.com": ["192.0.2.1", "2001:db8::1"]})

    assert ForwardConfirmation.points_back(resolver, "host.example.com", "2001:DB8::1")
    assert ForwardConfirmation.points_back(resolver, "host.example.com", "::ffff:192.0.2.1")
    assert not ForwardConfirmation.points_back(resolver, "host.example.com", "192.0.2.2")
    assert not ForwardConfirmation.points_back(resolver, "nowhere.example.com", "192.0.2.1")
