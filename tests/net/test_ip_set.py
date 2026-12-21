import pytest

from shieldon.net.ip_address import IpAddress
from shieldon.net.ip_range import IpRange
from shieldon.net.ip_set import IpSet


@pytest.mark.parametrize(
    ("entry", "ip", "expected"),
    [
        pytest.param("192.0.2.1", "192.0.2.1", True, id="exact match"),
        pytest.param("192.0.2.1", "192.0.2.2", False, id="exact mismatch"),
        pytest.param("192.0.2.0/24", "192.0.2.255", True, id="/24 inside"),
        pytest.param("192.0.2.0/24", "192.0.3.0", False, id="/24 outside"),
        pytest.param("192.0.2.77/24", "192.0.2.1", True, id="host bits in notation"),
        pytest.param("10.0.0.6/31", "10.0.0.7", True, id="/31 odd boundary"),
        pytest.param("10.0.0.6/31", "10.0.0.8", False, id="/31 outside"),
        pytest.param("128.0.0.0/1", "255.255.255.255", True, id="/1 upper half"),
        pytest.param("128.0.0.0/1", "127.255.255.255", False, id="/1 lower half"),
        pytest.param("0.0.0.0/0", "203.0.113.9", True, id="/0 matches everything"),
        pytest.param("203.0.113.9/32", "203.0.113.9", True, id="/32"),
    ],
)
def test_matches_ipv4_addresses_and_ranges(entry: str, ip: str, expected: bool) -> None:
    assert IpRange.parse(entry).contains(ip) is expected


@pytest.mark.parametrize(
    ("entry", "ip", "expected"),
    [
        pytest.param(
            "2001:db8::1",
            "2001:0db8:0000:0000:0000:0000:0000:0001",
            True,
            id="compressed and expanded forms",
        ),
        pytest.param("2001:DB8::/32", "2001:db8:ffff::1", True, id="upper case"),
        pytest.param("2001:db8::/32", "2001:db9::1", False, id="/32 outside"),
        pytest.param(
            "2001:db8:1:2::/64", "2001:db8:1:2:ffff:ffff:ffff:ffff", True, id="/64 inside"
        ),
        pytest.param("2001:db8:1:2::/64", "2001:db8:1:3::", False, id="/64 outside"),
        pytest.param("2001:db8::/127", "2001:db8::1", True, id="/127"),
        pytest.param("2001:db8::1/128", "2001:db8::2", False, id="/128 mismatch"),
        pytest.param("::/0", "fe80::1", True, id="/0"),
        pytest.param("::1", "::1", True, id="loopback"),
    ],
)
def test_matches_ipv6_addresses_and_ranges(entry: str, ip: str, expected: bool) -> None:
    assert IpRange.parse(entry).contains(ip) is expected


def test_never_matches_across_address_families() -> None:
    assert not IpRange.parse("0.0.0.0/0").contains("2001:db8::1")
    assert not IpRange.parse("::/0").contains("192.0.2.1")


def test_treats_ipv4_mapped_ipv6_addresses_as_ipv4() -> None:
    assert IpRange.parse("192.0.2.0/24").contains("::ffff:192.0.2.10")
    assert IpRange.parse("::ffff:192.0.2.0/120").contains("192.0.2.10")
    assert IpSet.of(["192.0.2.10"]).contains("::ffff:192.0.2.10")
    assert IpAddress.equals("::ffff:192.0.2.10", "192.0.2.10")


@pytest.mark.parametrize(
    "entry",
    [
        "",
        "not-an-ip",
        "192.0.2.1/33",
        "192.0.2.1/",
        "192.0.2.1/-1",
        "192.0.2.1/08",
        "192.0.2.1/2a",
        "2001:db8::/129",
        "256.0.0.1",
        "192.0.2",
        "2001:db8::g",
        "192.0.2.1/24/8",
        "fe80::1%eth0",
        "192.0.2.1/\uff12",  # a full-width digit
    ],
)
def test_rejects_malformed_entries(entry: str) -> None:
    with pytest.raises(ValueError, match="is not a valid IP address or CIDR range"):
        IpRange.parse(entry)


def test_rejects_non_string_list_entries() -> None:
    with pytest.raises(ValueError, match=r"^IP lists must contain strings, int given\.$"):
        IpSet.of([123])


def test_reports_which_entry_matched_as_written() -> None:
    ips = IpSet.of(["192.0.2.1", " 198.51.100.0/24 ", "2001:db8::/32"])

    assert ips.match("192.0.2.1") == "192.0.2.1"
    assert ips.match("198.51.100.20") == "198.51.100.0/24"
    assert ips.match("2001:db8::abcd") == "2001:db8::/32"
    assert ips.match("203.0.113.1") is None
    assert ips.match("garbage") is None
    assert not ips.is_empty()
    assert IpSet.of([]).is_empty()


def test_builds_per_client_keys_that_group_an_ipv6_subscriber() -> None:
    assert IpAddress.client_key("192.0.2.1") == "192.0.2.1"
    assert IpAddress.client_key("::ffff:192.0.2.1") == "192.0.2.1"
    assert IpAddress.client_key("2001:db8:1:2:aaaa::1") == "2001:db8:1:2::/64"
    assert IpAddress.client_key("2001:db8:1:2:bbbb::9") == "2001:db8:1:2::/64"
    assert IpAddress.client_key("2001:db8:1:2:aaaa::1", 128) == "2001:db8:1:2:aaaa::1"
    assert IpAddress.client_key("2001:db8:1:2:aaaa::1", 48) == "2001:db8:1::/48"


def test_checks_what_its_constructor_is_given_as_of_does() -> None:
    assert IpSet(["192.0.2.1", "198.51.100.0/24"]) == IpSet.of(["192.0.2.1", "198.51.100.0/24"])
    assert IpSet().is_empty()

    with pytest.raises(ValueError, match="IP lists must contain strings"):
        IpSet([7])


@pytest.mark.parametrize("build", [IpSet, IpSet.of])
def test_refuses_one_string_where_a_list_of_entries_is_wanted(build: object) -> None:
    with pytest.raises(TypeError, match=r"^The IP list must be a list, not one string\.$"):
        build("10.0.0.1")  # type: ignore[operator]
