"""PHP string semantics the port keeps where they decide a result.

PHP's ``trim()``, ``strtolower()`` and ``strtoupper()`` work on ASCII only,
where Python's ``str.strip()``, ``str.lower()`` and ``str.upper()`` reach
further. PHP's ``intdiv()`` rounds toward zero, where Python's ``//`` rounds
toward negative infinity. ``get_debug_type()`` names values in PHP terms,
where ``type()`` names them in Python's. ``try_from()`` is an enum's
``tryFrom()`` on a value read from a form or a store, which may not be a
string. These helpers keep the PHP behaviour where a message or a
comparison depends on it.
"""

from enum import StrEnum
from typing import Final

# The characters PHP's trim() strips by default: " \t\n\r\0\x0B".
WHITESPACE: Final = " \t\n\r\0\x0b"

_LOWER: Final = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")
_UPPER: Final = str.maketrans("abcdefghijklmnopqrstuvwxyz", "ABCDEFGHIJKLMNOPQRSTUVWXYZ")


def trim(value: str, characters: str = WHITESPACE) -> str:
    """PHP's trim(): strip only PHP's whitespace (or ``characters``) from both ends."""
    return value.strip(characters)


def lower(value: str) -> str:
    """PHP's strtolower(): lower-case ASCII letters only."""
    return value.translate(_LOWER)


def upper(value: str) -> str:
    """PHP's strtoupper(): upper-case ASCII letters only."""
    return value.translate(_UPPER)


def intdiv(dividend: int, divisor: int) -> int:
    """PHP's intdiv(): integer division rounded toward zero (Python's ``//`` floors)."""
    quotient = abs(dividend) // abs(divisor)
    return quotient if (dividend < 0) == (divisor < 0) else -quotient


def try_from[E: StrEnum](kind: type[E], value: object) -> E | None:
    """PHP's ``Enum::tryFrom()`` on a value that may not be a string: None unless it is a case's."""
    if not isinstance(value, str):
        return None
    try:
        return kind(value)
    except ValueError:
        return None


def debug_type(value: object) -> str:
    """The name PHP's get_debug_type() gives a value of the same kind."""
    if value is None:
        return "null"
    for kind, name in _DEBUG_TYPES:
        if isinstance(value, kind):
            return name
    return type(value).__qualname__


# bool before int: a bool is an int in Python.
_DEBUG_TYPES: Final[tuple[tuple[type | tuple[type, ...], str], ...]] = (
    (bool, "bool"),
    (int, "int"),
    (float, "float"),
    (str, "string"),
    ((list, tuple, dict), "array"),
)
