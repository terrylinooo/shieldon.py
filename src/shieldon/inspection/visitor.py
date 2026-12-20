"""An immutable snapshot of the request the firewall inspects."""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import final

from shieldon import _php
from shieldon.http.request_path import RequestPath
from shieldon.net.ip_address import IpAddress


@final
@dataclass(frozen=True, slots=True, init=False)
class Visitor:
    """An immutable snapshot of the request the firewall inspects.

    Platform adapters build it: the WSGI and ASGI middleware, or
    ``VisitorFactory``. The core never reads process-wide state.

    - ``ip``: the client IP in canonical form (``IpAddress.canonical()``):
      IPv6 lower case and compressed, IPv4-mapped IPv6 as plain IPv4. Every
      spelling of one address therefore counts, matches and logs as the
      same visitor. Raises ValueError when it is not an address.
    - ``headers``: header values keyed by lower-cased name.
    - ``path``: the path as requested, still percent-encoded, without the
      query string.
    - ``router_path``: ``path`` as a router matches it
      (``RequestPath.routed()``).
    - ``normalized_path``: ``path`` resolved (``RequestPath.normalize()``),
      so "/x/../admin" is "/admin".
    - ``host``: the host the app takes the request for, without the port;
      None when the adapter does not say.
    - ``scheme``: "http" or "https", as the app sees it; None when the
      adapter does not say.
    """

    ip: str
    user_agent: str
    headers: Mapping[str, str]
    session_id: str | None
    method: str
    path: str
    host: str | None
    scheme: str | None
    router_path: str
    normalized_path: str

    # Compared by value but not hashable: its headers are a mapping.
    __hash__ = None  # type: ignore[assignment]

    def __init__(
        self,
        ip: str,
        user_agent: str = "",
        headers: Mapping[str, str] | None = None,
        session_id: str | None = None,
        method: str = "GET",
        path: str = "/",
        host: str | None = None,
        scheme: str | None = None,
    ) -> None:
        canonical = IpAddress.canonical(ip)
        if canonical is None:
            msg = f'"{ip}" is not a valid IP address.'
            raise ValueError(msg)

        lowered = {_php.lower(name): value for name, value in (headers or {}).items()}
        fields = {
            "ip": canonical,
            "user_agent": user_agent,
            "headers": MappingProxyType(lowered),
            "session_id": session_id,
            "method": method,
            "path": path,
            "host": host,
            "scheme": scheme,
            "router_path": RequestPath.routed(path),
            "normalized_path": RequestPath.normalize(path),
        }
        for name, value in fields.items():
            object.__setattr__(self, name, value)

    def header(self, name: str) -> str | None:
        return self.headers.get(_php.lower(name))

    def cookie(self, name: str) -> str | None:
        """Read a cookie from the raw Cookie header.

        The raw header is used on purpose: framework cookie handling must not
        hide cookies set by scripts. The first occurrence wins; values are
        returned as sent, not decoded.
        """
        header = self.header("cookie")

        if header is None or name == "":
            return None

        for pair in header.split(";"):
            parts = pair.split("=", 1)
            if len(parts) == 2 and _php.trim(parts[0]) == name:
                return _php.trim(parts[1])

        return None
