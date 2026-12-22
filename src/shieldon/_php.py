"""PHP string semantics the port keeps where they decide a result.

PHP's ``trim()``, ``strtolower()`` and ``strtoupper()`` work on ASCII only,
where Python's ``str.strip()``, ``str.lower()`` and ``str.upper()`` reach
further. PHP's ``intdiv()`` rounds toward zero, where Python's ``//`` rounds
toward negative infinity. ``get_debug_type()`` names values in PHP terms,
where ``type()`` names them in Python's. ``try_from()`` is an enum's
``tryFrom()`` on a value read from a form or a store, which may not be a
string. ``nests_to()`` counts nesting as ``json_decode()``'s depth limit
does. ``utf8_bytes()`` is the byte string PHP holds for a text, for any
text Python can hold. ``random_int()`` is PHP's ``random_int()``, an
inclusive range drawn from the CSPRNG (``secrets``). ``is_int()`` is PHP's
``is_int()``, false for a bool, which Python takes as an int.
``refuse_one_string()`` refuses one string where PHP's ``array`` type wants a
list, which Python would iterate character by character. These helpers keep
the PHP behaviour where a message or a comparison depends on it.
"""

import re
import secrets
from enum import StrEnum
from typing import Final, TypeGuard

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


def nests_to(value: object, depth: int) -> bool:
    """Whether lists and dicts nest ``depth`` deep in ``value``, without recursion.

    ``json_decode($json, depth: $depth)`` refuses exactly the documents for
    which this is true.
    """
    pending: list[tuple[object, int]] = [(value, 1)]

    while pending:
        item, level = pending.pop()

        if isinstance(item, dict):
            children: list[object] = list(item.values())
        elif isinstance(item, list):
            children = item
        else:
            continue

        if level >= depth:
            return True

        pending.extend((child, level + 1) for child in children)

    return False


def text_nests_to(text: str, depth: int) -> bool:
    """Whether ``[`` and ``{`` outside strings open ``depth`` deep in ``text``.

    The same count as ``nests_to()``, read from JSON text that may not
    parse: ``json_decode()`` refuses a document for its depth as soon as
    the nesting goes past the limit, before any syntax error further on.
    """
    level = 0
    in_string = escaped = False

    for char in text:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char in "[{":
            level += 1
            if level >= depth:
                return True
        elif char in "]}":
            level -= 1

    return False


# Lone surrogates that are not the bytes ``surrogateescape`` stands in for.
_FOREIGN_SURROGATES: Final = re.compile("([\ud800-\udc7f\udd00-\udfff]+)")


def utf8_bytes(text: str) -> bytes:
    """``text`` in UTF-8, with the bytes ``surrogateescape`` kept given back as they were.

    Any other lone surrogate, which no bytes decode to, is encoded as its
    own three bytes (``surrogatepass``), so every text has bytes to hash.
    """
    try:
        return text.encode("utf-8", "surrogateescape")
    except UnicodeEncodeError:
        return b"".join(
            part.encode("utf-8", "surrogatepass" if index % 2 else "surrogateescape")
            for index, part in enumerate(_FOREIGN_SURROGATES.split(text))
        )


def random_int(low: int, high: int) -> int:
    """PHP's random_int(): a number from ``low`` to ``high`` inclusive, from the CSPRNG.

    Raise ValueError when ``low`` is greater than ``high``, as PHP does.
    """
    if low > high:
        msg = "random_int(): Argument #1 ($min) must be less than or equal to argument #2 ($max)"
        raise ValueError(msg)
    return low + secrets.randbelow(high - low + 1)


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


def is_int(value: object) -> TypeGuard[int]:
    """PHP's ``is_int()``: an int that is not a bool."""
    return isinstance(value, int) and not isinstance(value, bool)


def refuse_one_string(value: object, what: str) -> None:
    """Raise TypeError when ``value`` is one string (or bytes) where a list is wanted.

    PHP's ``array`` type refuses it; Python would read it as one item per
    character. ``what`` names the argument ("The order").
    """
    if isinstance(value, str | bytes):
        msg = f"{what} must be a list, not one string."
        raise TypeError(msg)
