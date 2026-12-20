"""PHP's URL encodings, as the CAPTCHA drivers use them (internal)."""

from collections.abc import Mapping
from urllib.parse import quote, quote_plus

from shieldon import _php


def rawurlencode(value: str) -> str:
    """PHP's rawurlencode(): RFC 3986, only letters, digits and "-_.~" left as they are."""
    return quote(_php.utf8_bytes(value), safe="-_.~")


def form_encode(fields: Mapping[str, str]) -> str:
    """``http_build_query($fields, '', '&', PHP_QUERY_RFC1738)``: spaces as "+", "~" encoded."""
    return "&".join(f"{_form(name)}={_form(value)}" for name, value in fields.items())


def _form(value: str) -> str:
    return quote_plus(_php.utf8_bytes(value), safe="").replace("~", "%7E")
