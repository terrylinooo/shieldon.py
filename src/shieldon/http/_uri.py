"""What quote() keeps as it is in a request target, and WSGI's native strings (internal)."""

from typing import Final

from shieldon import _php

# RFC 3986's pchar and "/", besides letters and digits: a path quoted back.
PATH_SAFE: Final = "/!$&'()*+,;=:@-._~"
# The same and "?": a query string quoted back.
QUERY_SAFE: Final = PATH_SAFE + "?"


def native_bytes(value: str) -> bytes:
    """The bytes of a WSGI "native string", which PEP 3333 decodes as latin-1.

    A string with a character beyond latin-1 is not a native string: the
    server decoded the bytes as text (UTF-8), so it is encoded back as
    UTF-8. A string within latin-1 cannot be told apart and is taken as
    PEP 3333 says.
    """
    try:
        return value.encode("latin-1")
    except UnicodeEncodeError:
        # Not a native string after all: a server that decoded the target as text.
        # utf8_bytes never raises, even on a lone surrogate no bytes decode to.
        return _php.utf8_bytes(value)
