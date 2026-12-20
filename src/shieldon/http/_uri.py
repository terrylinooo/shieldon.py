"""What quote() keeps as it is in a request target (internal)."""

from typing import Final

# RFC 3986's pchar and "/", besides letters and digits: a path quoted back.
PATH_SAFE: Final = "/!$&'()*+,;=:@-._~"
# The same and "?": a query string quoted back.
QUERY_SAFE: Final = PATH_SAFE + "?"
