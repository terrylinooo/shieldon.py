import pytest

from shieldon import _php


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
