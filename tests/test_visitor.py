import dataclasses

import pytest

from shieldon.inspection.visitor import Visitor


def test_normalizes_header_names_to_lower_case() -> None:
    visitor = Visitor("203.0.113.7", headers={"User-Agent": "curl/8", "X-Custom": "yes"})

    assert visitor.header("user-agent") == "curl/8"
    assert visitor.header("X-CUSTOM") == "yes"
    assert visitor.header("missing") is None


def test_accepts_ipv6_addresses() -> None:
    assert Visitor("2001:db8::1").ip == "2001:db8::1"


def test_keeps_the_ip_in_canonical_form_so_every_spelling_is_one_visitor() -> None:
    assert Visitor("2001:DB8:0:0:0:0:0:1").ip == "2001:db8::1"
    assert Visitor("::ffff:203.0.113.7").ip == "203.0.113.7"


def test_rejects_an_invalid_ip_address() -> None:
    with pytest.raises(ValueError, match=r'^"not-an-ip" is not a valid IP address\.$'):
        Visitor("not-an-ip")


def test_reads_cookies_from_the_raw_cookie_header() -> None:
    visitor = Visitor("203.0.113.7", headers={"Cookie": "a=1; ssjd = 2 ;b=x=y; ssjd=3; flag"})

    assert visitor.cookie("ssjd") == "2"
    assert visitor.cookie("b") == "x=y"
    assert visitor.cookie("flag") is None
    assert visitor.cookie("missing") is None
    assert visitor.cookie("") is None
    assert Visitor("203.0.113.7").cookie("a") is None


def test_is_an_immutable_value() -> None:
    visitor = Visitor("203.0.113.7", "curl/8", {"Accept": "*/*"}, "s1", "POST", "/a", "x", "https")

    assert visitor == Visitor(
        "203.0.113.7", "curl/8", {"accept": "*/*"}, "s1", "POST", "/a", "x", "https"
    )
    assert visitor != Visitor("203.0.113.7")
    assert (visitor.host, visitor.scheme, visitor.session_id) == ("x", "https", "s1")

    with pytest.raises(dataclasses.FrozenInstanceError):
        visitor.ip = "192.0.2.1"  # type: ignore[misc]
    with pytest.raises(TypeError):
        visitor.headers["accept"] = "text/html"  # type: ignore[index]


def test_compares_by_value_but_is_not_hashable() -> None:
    visitor = Visitor("192.0.2.1", headers={"A": "1"})

    assert visitor == Visitor("192.0.2.1", headers={"a": "1"})
    with pytest.raises(TypeError, match="unhashable"):
        hash(visitor)
