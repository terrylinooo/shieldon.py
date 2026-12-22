import pytest

from shieldon import _php
from shieldon.enums.action import Action


@pytest.mark.parametrize(
    ("value", "name"),
    [
        (None, "null"),
        (True, "bool"),
        (1, "int"),
        (1.5, "float"),
        ("x", "string"),
        ([1], "array"),
        ((1,), "array"),
        ({"a": 1}, "array"),
        (object(), "object"),
        (_php, "module"),
    ],
)
def test_names_values_as_php_get_debug_type_does(value: object, name: str) -> None:
    assert _php.debug_type(value) == name


def test_trims_and_changes_case_as_php_does() -> None:
    assert _php.trim("\0 \t\n\r\x0bx\x0b") == "x"
    # PHP's trim() keeps the non-breaking space and other Unicode spaces.
    spaced = chr(0xA0) + "x" + chr(0x2003)
    assert _php.trim(spaced) == spaced
    assert _php.trim("..x..", ".") == "x"
    assert _php.lower("ÀBC") == "Àbc"
    assert _php.upper("àbc ß") == "àBC ß"


@pytest.mark.parametrize(
    ("dividend", "divisor", "quotient"),
    [(7, 2, 3), (-7, 2, -3), (7, -2, -3), (-7, -2, 3), (0, 5, 0), (1_728_000_000, 60, 28_800_000)],
)
def test_divides_toward_zero_as_php_intdiv_does(dividend: int, divisor: int, quotient: int) -> None:
    assert _php.intdiv(dividend, divisor) == quotient


def test_try_from_reads_a_case_by_its_value_and_nothing_else() -> None:
    assert _php.try_from(Action, "deny") is Action.DENY
    assert _php.try_from(Action, "block") is None
    assert _php.try_from(Action, 1) is None
    assert _php.try_from(Action, None) is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("é", b"\xc3\xa9"),
        # A byte surrogateescape kept is given back as that byte.
        ("a\udcff", b"a\xff"),
        # A lone surrogate no bytes decode to keeps its own three bytes.
        ("a\ud800b\udcff", b"a\xed\xa0\x80b\xff"),
        ("\udfff\ud800", b"\xed\xbf\xbf\xed\xa0\x80"),
    ],
)
def test_utf8_bytes_encodes_any_text_python_can_hold(text: str, expected: bytes) -> None:
    assert _php.utf8_bytes(text) == expected


def test_random_int_draws_from_the_whole_inclusive_range() -> None:
    seen = {_php.random_int(-1, 2) for _ in range(400)}

    assert seen == {-1, 0, 1, 2}
    assert _php.random_int(5, 5) == 5


def test_random_int_refuses_an_empty_range() -> None:
    with pytest.raises(ValueError, match="must be less than or equal"):
        _php.random_int(2, 1)


def test_is_int_refuses_a_bool_as_php_is_int_does() -> None:
    assert _php.is_int(3)
    assert _php.is_int(-1)
    assert not _php.is_int(True)
    assert not _php.is_int(False)
    assert not _php.is_int(3.0)
    assert not _php.is_int("3")


@pytest.mark.parametrize("value", ["ip", b"ip"], ids=["str", "bytes"])
def test_refuse_one_string_refuses_a_string_for_a_list(value: object) -> None:
    with pytest.raises(TypeError, match=r"^The order must be a list, not one string\.$"):
        _php.refuse_one_string(value, "The order")


def test_refuse_one_string_takes_a_list_or_a_tuple() -> None:
    _php.refuse_one_string(["ip"], "The order")
    _php.refuse_one_string(("ip",), "The order")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param("[[[", True, id="three open"),
        pytest.param("[[]", False, id="closed before the third"),
        pytest.param('[{"a": [', True, id="objects count"),
        pytest.param('["[[[", ', False, id="brackets in a string"),
        pytest.param('["\\"[[[", ', False, id="an escaped quote keeps the string open"),
        pytest.param('["\\\\", [[', True, id="an escaped backslash ends the escape"),
    ],
)
def test_text_nests_to_counts_open_brackets_outside_strings(text: str, expected: bool) -> None:
    assert _php.text_nests_to(text, 3) is expected
