"""PHP's URL encodings, as the edge drivers use them (internal)."""

from collections.abc import Mapping
from urllib.parse import quote, unquote_to_bytes

from shieldon import _php


def rawurlencode(value: str | bytes) -> str:
    """PHP's rawurlencode(): RFC 3986, only letters, digits and "-_.~" left as they are."""
    return quote(value if isinstance(value, bytes) else _php.utf8_bytes(value), safe="-_.~")


def rawurldecode(value: str) -> bytes:
    """PHP's rawurldecode(): "%XX" decoded to its byte, "+" left as it is."""
    return unquote_to_bytes(value)


def build_query(fields: Mapping[str, str]) -> str:
    """``http_build_query($fields, '', '&', PHP_QUERY_RFC3986)``."""
    return "&".join(f"{rawurlencode(name)}={rawurlencode(value)}" for name, value in fields.items())
