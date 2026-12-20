import pytest

from shieldon.net.ip_address import IpAddress, inet_ntop, inet_pton


@pytest.mark.parametrize(
    ("ip", "canonical"),
    [
        pytest.param("192.0.2.1", "192.0.2.1", id="IPv4"),
        pytest.param("2001:DB8:0:0:0:0:0:1", "2001:db8::1", id="IPv6 upper case, uncompressed"),
        pytest.param("::ffff:192.0.2.1", "192.0.2.1", id="IPv4-mapped"),
        pytest.param("::FFFF:C000:0201", "192.0.2.1", id="IPv4-mapped in hex"),
        pytest.param("192.0.2.300", None, id="not an address"),
        pytest.param("192.0.2.0/24", None, id="a range"),
    ],
)
def test_writes_addresses_in_canonical_form(ip: str, canonical: str | None) -> None:
    assert IpAddress.canonical(ip) == canonical


@pytest.mark.parametrize(
    ("ip", "prefix", "key"),
    [
        pytest.param("192.0.2.1", 64, "192.0.2.1", id="IPv4"),
        pytest.param("::ffff:192.0.2.1", 64, "192.0.2.1", id="IPv4-mapped"),
        pytest.param("2001:db8:1:2:3:4:5:6", 64, "2001:db8:1:2::/64", id="IPv6 /64"),
        pytest.param("2001:db8:1:2:3:4:5:6", 48, "2001:db8:1::/48", id="IPv6 /48"),
        pytest.param("2001:DB8::1", 128, "2001:db8::1", id="IPv6 whole"),
        pytest.param("unknown", 64, "unknown", id="not an address, kept as given"),
    ],
)
def test_keys_clients_by_ipv4_address_or_ipv6_network(ip: str, prefix: int, key: str) -> None:
    assert IpAddress.client_key(ip, prefix) == key


@pytest.mark.parametrize("prefix", [0, 129])
def test_refuses_an_ipv6_prefix_out_of_range(prefix: int) -> None:
    with pytest.raises(ValueError, match=f"between 1 and 128, {prefix} given"):
        IpAddress.assert_ipv6_prefix(prefix)


def test_accepts_an_ipv6_prefix_in_range() -> None:
    IpAddress.assert_ipv6_prefix(1)
    IpAddress.assert_ipv6_prefix(128)


@pytest.mark.parametrize(
    "ip",
    [
        "01.2.3.4",
        " 192.0.2.1",
        "192.0.2.1 ",
        "fe80::1%eth0",
        "1::2:3:4:5:6:7:8",
        "\uff11.2.3.4",  # a full-width digit
        "",
        "1.2.3",
        ":1:2:3:4:5:6:7",
    ],
)
def test_refuses_what_php_filter_var_refuses(ip: str) -> None:
    assert inet_pton(ip) is None
    assert IpAddress.pack(ip) is None


@pytest.mark.parametrize(
    ("ip", "text"),
    [
        pytest.param("::", "::", id="all zero"),
        pytest.param("::1", "::1", id="loopback"),
        pytest.param("::1.2.3.4", "::1.2.3.4", id="IPv4-compatible"),
        pytest.param("::ffff:0:0", "::ffff:0.0.0.0", id="mapped, kept whole"),
        pytest.param("::ffff:0:1.2.3.4", "::ffff:0:102:304", id="translated"),
        pytest.param("1:0:0:2:0:0:0:3", "1:0:0:2::3", id="longest run"),
        pytest.param("1:0:0:2:3:0:0:4", "1::2:3:0:0:4", id="first of equal runs"),
        pytest.param("1:0:2:3:4:5:6:7", "1:0:2:3:4:5:6:7", id="a single zero group"),
        pytest.param("1:2:3:4:5:6:7::", "1:2:3:4:5:6:7:0", id="a trailing zero group"),
        pytest.param("1::", "1::", id="trailing run"),
        pytest.param("0:0:0:0:0:1:0:0", "::1:0:0", id="leading run"),
    ],
)
def test_writes_ipv6_as_glibc_inet_ntop_does(ip: str, text: str) -> None:
    packed = inet_pton(ip)

    assert packed is not None
    assert inet_ntop(packed) == text


def test_equals_compares_canonical_forms() -> None:
    assert IpAddress.equals("2001:db8::1", "2001:DB8:0::1")
    assert not IpAddress.equals("2001:db8::1", "2001:db8::2")
    assert not IpAddress.equals("garbage", "garbage")
