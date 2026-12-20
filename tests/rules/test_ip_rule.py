from collections.abc import Iterator

import pytest

from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.visitor import Visitor


def test_passes_visitors_on_neither_list_to_the_next_stage() -> None:
    assert IpRule(["192.0.2.1"], ["198.51.100.0/24"]).inspect(Visitor("203.0.113.1")) is None


@pytest.mark.parametrize("ip", ["192.0.2.1", "2001:db8:dead:beef::1", "::ffff:192.0.2.1"])
def test_allows_listed_addresses_and_ranges(ip: str) -> None:
    verdict = IpRule(allow=["192.0.2.1", "2001:db8::/32"]).inspect(Visitor(ip))

    assert verdict is not None
    assert verdict.action is Action.ALLOW
    assert verdict.reason is Reason.IP_ALLOWED


def test_denies_listed_addresses_and_ranges_and_names_the_entry() -> None:
    verdict = IpRule(deny=["198.51.100.0/24", "2001:db8::/48"]).inspect(Visitor("2001:db8:0:1::9"))

    assert verdict is not None
    assert verdict.action is Action.DENY
    assert verdict.reason is Reason.IP_DENIED
    assert verdict.detail == "2001:db8::/48"


def test_lets_the_allow_list_win_over_the_deny_list() -> None:
    verdict = IpRule(["192.0.2.7"], ["192.0.2.0/24"]).inspect(Visitor("192.0.2.7"))

    assert verdict is not None
    assert verdict.reason is Reason.IP_ALLOWED


def test_denies_everyone_else_when_deny_all_is_on() -> None:
    rule = IpRule(["192.0.2.7"], deny_all=True)
    allowed = rule.inspect(Visitor("192.0.2.7"))
    denied = rule.inspect(Visitor("192.0.2.8"))

    assert allowed is not None
    assert allowed.action is Action.ALLOW
    assert denied is not None
    assert denied.action is Action.DENY
    assert denied.reason is Reason.IP_DENIED
    assert denied.detail == "not on the allow list"


def test_accepts_any_iterable_list() -> None:
    def entries() -> Iterator[str]:
        yield "192.0.2.1"

    verdict = IpRule(deny=entries()).inspect(Visitor("192.0.2.1"))

    assert verdict is not None
    assert verdict.action is Action.DENY


def test_fails_loudly_on_a_malformed_entry_instead_of_ignoring_it() -> None:
    with pytest.raises(
        ValueError, match=r'^"192\.0\.2\.300" is not a valid IP address or CIDR range\.$'
    ):
        IpRule(deny=["192.0.2.0/24", "192.0.2.300"])
