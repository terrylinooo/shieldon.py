import pytest

from shieldon.net.ip_range import IpRange


@pytest.mark.parametrize(
    ("notation", "cidr", "prefix", "ipv4"),
    [
        pytest.param("192.0.2.1", "192.0.2.1/32", 32, True, id="address"),
        pytest.param("192.0.2.77/24", "192.0.2.0/24", 24, True, id="range, host bits set"),
        pytest.param("2001:0DB8:0000::0001", "2001:db8::1/128", 128, False, id="IPv6 written long"),
        pytest.param("2001:db8:1:2::/48", "2001:db8:1::/48", 48, False, id="IPv6 range"),
        pytest.param("::ffff:192.0.2.1", "192.0.2.1/32", 32, True, id="IPv4-mapped"),
    ],
)
def test_gives_the_canonical_cidr_form_the_prefix_and_the_family(
    notation: str, cidr: str, prefix: int, ipv4: bool
) -> None:
    parsed = IpRange.parse(notation)

    assert parsed.cidr() == cidr
    assert parsed.prefix() == prefix
    assert parsed.is_ipv4() is ipv4


@pytest.mark.parametrize(
    ("a", "b", "overlap"),
    [
        pytest.param("10.1.2.3", "10.0.0.0/8", True, id="address in range"),
        pytest.param("8.8.8.8", "8.8.8.8/32", True, id="same address"),
        pytest.param("10.0.0.0/8", "11.0.0.0/8", False, id="disjoint"),
        pytest.param("2001:db8::/32", "2001:db8:1::/48", True, id="nested IPv6"),
        pytest.param("0.0.0.0/0", "::/0", False, id="IPv4 and IPv6"),
    ],
)
def test_says_whether_two_ranges_share_an_address(a: str, b: str, overlap: bool) -> None:
    assert IpRange.parse(a).overlaps(IpRange.parse(b)) is overlap
    assert IpRange.parse(b).overlaps(IpRange.parse(a)) is overlap


def test_masks_a_binary_address() -> None:
    assert IpRange.mask(b"\xc0\x00\x02\xff", 25) == b"\xc0\x00\x02\x80"
    assert IpRange.mask(b"\xc0\x00\x02\xff", 0) == b"\x00\x00\x00\x00"
    assert IpRange.mask(b"\xc0\x00\x02\xff", 40) == b"\xc0\x00\x02\xff"


def test_keeps_a_wide_mapped_range_as_ipv6() -> None:
    wide = IpRange.parse("::ffff:0:0/80")

    assert wide.cidr() == "::/80"
    assert not wide.is_ipv4()
    assert not wide.contains("::ffff:192.0.2.1")


def test_checks_what_its_constructor_is_given_as_parse_does() -> None:
    assert IpRange(" 192.0.2.0/24 ") == IpRange.parse("192.0.2.0/24")

    with pytest.raises(ValueError, match="is not a valid IP address or CIDR range"):
        IpRange("192.0.2.0/33")
