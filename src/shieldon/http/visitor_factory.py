"""Builds a Visitor from a WSGI environ, an ASGI scope, server params or a plain request."""

import re
from collections.abc import Callable, Iterable, Mapping
from typing import Any, Final, Self, final
from urllib.parse import quote

from shieldon import _php
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http._uri import PATH_SAFE, native_bytes
from shieldon.http.edge_ranges import EdgeRanges
from shieldon.http.proxy_ranges import ProxyRanges
from shieldon.inspection.visitor import Visitor
from shieldon.net.ip_address import IpAddress
from shieldon.net.ip_set import IpSet

_HEADER_NAME: Final = re.compile(r"[A-Za-z0-9-]+")
_BRACKETED: Final = re.compile(r"\[([^\]]+)\](?::[0-9]+)?")
_IPV4_PORT: Final = re.compile(r"([0-9.]+):[0-9]+")
# A cookie name is an RFC 6265 token; a value holds no ";", "," or white space.
_COOKIE_NAME: Final = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+")
_COOKIE_VALUE: Final = re.compile(r"[^;,\s\x00-\x1f\x7f]*")
# A raw request target keeps its ASCII as sent; only the other bytes are encoded.
_ASCII: Final = "".join(map(chr, range(128)))
_SCHEME: Final = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789+-.")
_DIGITS: Final = frozenset("0123456789")
_CONTROL_TO_UNDERSCORE: Final = str.maketrans(dict.fromkeys([*range(32), 127], "_"))

# What the middleware and the panel take: a factory, or a function that gives
# the one in force (``Setup.visitors()``, which follows the edge's ranges).
type VisitorSource = VisitorFactory | Callable[[], VisitorFactory]


@final
class VisitorFactory:
    """Builds a Visitor from a WSGI environ, an ASGI scope or a $_SERVER-shaped dict.

    The client IP is REMOTE_ADDR unless REMOTE_ADDR is one of the trusted
    proxies. Only then is the forwarding header read, from right to left:
    trusted proxies are skipped and the first address that is not one is
    the client. A malformed entry stops the walk at the last trusted hop, so
    a forged header can never inject an address. If every hop is trusted,
    the left-most one is the client.

    Supported headers: X-Forwarded-For (the default), RFC 7239 Forwarded,
    and any single-address header such as CF-Connecting-IP or X-Real-IP.

    ``for_edge()`` sets it up for a site behind Cloudflare, CloudFront,
    Google's load balancer or Azure Front Door, with their published ranges.
    """

    # The most entries trailing_hops may skip.
    MAX_TRAILING_HOPS: Final = 10

    def __init__(
        self,
        trusted_proxies: Iterable[str] = (),
        forwarded_header: str = "X-Forwarded-For",
        trailing_hops: int = 0,
        appending_proxies: Iterable[str] = (),
        *,
        trust_unix_socket: bool = False,
    ) -> None:
        """Raise ValueError when a proxy entry, the header name or ``trailing_hops`` is invalid.

        ``trust_unix_socket`` trusts a peer with no IP address, a proxy on
        the same host that reaches the server over a Unix socket (nginx in
        front of gunicorn or ``uvicorn --uds``, where REMOTE_ADDR is empty
        or the scope has no ``client``): the client's address is then read
        from the forwarding header as behind any trusted proxy. Turn it on
        only when nothing but your proxy can reach the socket.

        ``trailing_hops`` are the entries the proxies in ``appending_proxies``
        append to the header after the address they received the request
        from (Google's load balancer appends its own address after the
        client's): skipped when the walk passes such a proxy.
        ``appending_proxies`` are among the trusted ones; all of them when
        empty.
        """
        if _HEADER_NAME.fullmatch(forwarded_header) is None:
            msg = f'"{forwarded_header}" is not a valid header name.'
            raise ValueError(msg)

        if trailing_hops < 0 or trailing_hops > self.MAX_TRAILING_HOPS:
            msg = (
                f"The trailing hops must be between 0 and {self.MAX_TRAILING_HOPS}, "
                f"{trailing_hops} given."
            )
            raise ValueError(msg)

        self._trusted_proxies = IpSet.of(trusted_proxies)
        appending = IpSet.of(appending_proxies)
        self._appending_proxies = self._trusted_proxies if appending.is_empty() else appending
        self._forwarded_header = _php.lower(forwarded_header)
        self._trailing_hops = trailing_hops
        self._trust_unix_socket = trust_unix_socket

    @staticmethod
    def of(source: VisitorSource) -> "VisitorFactory":
        """The factory ``source`` gives: itself, or what the function returns now."""
        return source if isinstance(source, VisitorFactory) else source()

    @classmethod
    def for_edge(
        cls,
        edge: TrustedEdge,
        ranges: ProxyRanges | None = None,
        proxies: Iterable[str] = (),
        *,
        trust_unix_socket: bool = False,
    ) -> Self:
        """A factory for a site behind ``edge``.

        Its ranges (``EdgeRanges.load()``) and ``proxies`` (your own load
        balancer between the edge and the server, say) are trusted, and the
        client's address is read from the edge's header. Raises ValueError
        when a proxy entry is invalid. ``trust_unix_socket`` is as in the
        constructor.
        """
        if ranges is None:
            ranges = EdgeRanges.load(edge)

        trusted = [*ranges.ranges, *proxies]

        return cls(
            trusted,
            edge.header(),
            edge.trailing_hops(),
            ranges.ranges,
            trust_unix_socket=trust_unix_socket,
        )

    def client_ip_from(self, remote_addr: str, headers: Mapping[str, str]) -> str:
        """The client's address for a request that came from ``remote_addr`` with ``headers``.

        ``headers`` have lower-case names. The result is as the Visitor
        would hold it.
        """
        return self._client_ip(_php.trim(remote_addr), headers.get(self._forwarded_header))

    def from_server_params(
        self, server: Mapping[Any, object], session_id: str | None = None
    ) -> Visitor:
        """Build a Visitor from a $_SERVER-shaped dict (CGI variables).

        REMOTE_ADDR, REQUEST_METHOD, REQUEST_URI, HTTP_* headers,
        CONTENT_TYPE and CONTENT_LENGTH; other keys and non-string values
        are ignored. REQUEST_URI is text: its characters outside ASCII are
        read as UTF-8 and percent-encoded, so "/café" and "/caf%C3%A9" are
        the same path. Raises ValueError when REMOTE_ADDR is missing or
        invalid.
        """
        uri = _string(server, "REQUEST_URI")

        return self._build(
            _string(server, "REMOTE_ADDR"),
            _cgi_headers(server),
            session_id,
            _string(server, "REQUEST_METHOD"),
            _path(_raw(uri.encode("utf-8", "surrogateescape"))),
        )

    def from_wsgi_environ(
        self, environ: Mapping[Any, object], session_id: str | None = None
    ) -> Visitor:
        """Build a Visitor from a WSGI environ (PEP 3333).

        As ``from_server_params()``. The raw path is REQUEST_URI or RAW_URI
        when the server gives one (most do), so an encoded "/" or "." is
        seen as sent; otherwise SCRIPT_NAME and PATH_INFO, which the server
        already decoded, encoded back. Bytes outside ASCII in the raw path
        are percent-encoded, so a path sent raw and the same path sent
        percent-encoded are one path. Each is read as a native string (its
        bytes as latin-1); one with a character beyond latin-1 came from a
        server that decoded it as text, and is read as UTF-8. Raises
        ValueError when REMOTE_ADDR is missing or invalid.
        """
        raw = _string(environ, "REQUEST_URI") or _string(environ, "RAW_URI")

        if raw:
            uri = _raw(native_bytes(raw))
        else:
            decoded = _string(environ, "SCRIPT_NAME") + _string(environ, "PATH_INFO")
            uri = quote(native_bytes(decoded), safe=PATH_SAFE)

        return self._build(
            _string(environ, "REMOTE_ADDR"),
            _cgi_headers(environ),
            session_id,
            _string(environ, "REQUEST_METHOD"),
            _path(uri),
        )

    def from_asgi_scope(
        self, scope: Mapping[Any, object], session_id: str | None = None
    ) -> Visitor:
        """Build a Visitor from an ASGI HTTP connection scope.

        REMOTE_ADDR is the scope's ``client`` host. Headers that repeat are
        joined with ", ", a repeated Cookie with "; " (HTTP/2 sends each
        cookie in a header of its own, RFC 9113 section 8.2.3). The path is
        ``raw_path`` when the server gives it, its bytes outside ASCII
        percent-encoded, ``path`` encoded back otherwise. Raises ValueError
        when the client address is missing or invalid.
        """
        headers = _joined(_pairs(scope.get("headers")))

        client = scope.get("client")
        remote_addr = client[0] if isinstance(client, list | tuple) and client else ""
        raw_path = scope.get("raw_path")
        path = scope.get("path")

        if isinstance(raw_path, bytes) and raw_path:
            uri = _raw(raw_path)
        elif isinstance(path, str):
            uri = quote(path.encode("utf-8", "surrogateescape"), safe=PATH_SAFE)
        else:
            uri = ""

        method = scope.get("method")

        return self._build(
            remote_addr if isinstance(remote_addr, str) else "",
            headers,
            session_id,
            method if isinstance(method, str) else "",
            _path(uri),
        )

    def from_request(
        self,
        remote_addr: str,
        *,
        method: str = "GET",
        target: str = "/",
        headers: Mapping[str, str] | Iterable[tuple[str, str]] = (),
        cookies: Mapping[str, str] | None = None,
        session_id: str | None = None,
    ) -> Visitor:
        """Build a Visitor from a plain description of a request.

        For a server or framework that is neither WSGI nor ASGI, in place of
        PHP's PSR-7 entry point. ``target`` is the request target as sent
        (path and query, or an absolute URL), read as ``from_server_params()``
        reads REQUEST_URI. ``headers`` is a mapping or (name, value) pairs;
        names are compared in lower case and a repeated header is joined
        with ", " (a repeated Cookie with "; "). ``cookies`` are added to the
        Cookie header. Raises ValueError when the address is missing or
        invalid, or a cookie name or value could not be sent in a header.
        """
        joined = _joined(headers.items() if isinstance(headers, Mapping) else headers)

        if cookies:
            sent = [joined["cookie"]] if joined.get("cookie") else []
            joined["cookie"] = "; ".join([*sent, *(_cookie(n, v) for n, v in cookies.items())])

        return self._build(
            remote_addr,
            joined,
            session_id,
            method,
            _path(_raw(target.encode("utf-8", "surrogateescape"))),
        )

    def _build(
        self,
        remote_addr: str,
        headers: dict[str, str],
        session_id: str | None,
        method: str,
        path: str,
    ) -> Visitor:
        if path == "":
            path = "/"
        elif not path.startswith("/"):
            path = "/" + path

        return Visitor(
            ip=self.client_ip_from(remote_addr, headers),
            user_agent=headers.get("user-agent", ""),
            headers=headers,
            session_id=session_id,
            method="GET" if method == "" else _php.upper(method),
            path=path,
        )

    def _client_ip(self, remote_addr: str, forwarded: str | None) -> str:
        if forwarded is None or not self._trusted_peer(remote_addr):
            return remote_addr

        client = remote_addr
        hops = list(reversed(self._hops(forwarded)))
        i = 0

        while True:
            # The proxy that sent the request on appended entries of its own
            # after the address it received it from.
            if self._trailing_hops > 0 and self._appending_proxies.contains(client):
                i += self._trailing_hops

            hop = hops[i] if i < len(hops) else None
            i += 1

            if hop is None:
                return client

            client = hop

            if not self._trusted_proxies.contains(hop):
                return hop

    def _trusted_peer(self, remote_addr: str) -> bool:
        if self._trust_unix_socket and (remote_addr == "" or remote_addr.startswith("unix:")):
            return True

        return self._trusted_proxies.contains(remote_addr)

    def _hops(self, value: str) -> list[str | None]:
        """The addresses in a forwarding header, left to right; None marks an invalid entry."""
        hops: list[str | None] = []

        for part in value.split(","):
            element: str | None = _php.trim(part)

            if self._forwarded_header == "forwarded":
                element = _forwarded_for(element or "")

            hops.append(None if element is None else _address(element))

        return hops


def _joined(pairs: Iterable[tuple[str, str]]) -> dict[str, str]:
    """Headers by lower-case name; a repeated one joined with ", ", a repeated Cookie with "; "."""
    joined: dict[str, str] = {}

    for name, value in pairs:
        key = _php.lower(name)
        glue = "; " if key == "cookie" else ", "
        joined[key] = f"{joined[key]}{glue}{value}" if key in joined else value

    return joined


def _cookie(name: str, value: str) -> str:
    """One "name=value" pair of a Cookie header."""
    if _COOKIE_NAME.fullmatch(name) is None or _COOKIE_VALUE.fullmatch(value) is None:
        msg = f'The cookie "{name}" cannot be sent in a Cookie header.'
        raise ValueError(msg)

    return f"{name}={value}"


def _forwarded_for(element: str) -> str | None:
    """The ``for`` parameter of one RFC 7239 element, unquoted."""
    for pair in element.split(";"):
        parts = pair.split("=", 1)

        if len(parts) == 2 and _php.lower(_php.trim(parts[0])) == "for":
            return _php.trim(parts[1]).strip('"')

    return None


def _address(value: str) -> str | None:
    """A bare IP address, or None.

    From "192.0.2.1", "192.0.2.1:8080", "2001:db8::1" or "[2001:db8::1]:8080".
    """
    match = _BRACKETED.fullmatch(value) or _IPV4_PORT.fullmatch(value)
    if match is not None:
        value = match[1]

    return value if IpAddress.pack(value) is not None else None


def _cgi_headers(server: Mapping[Any, object]) -> dict[str, str]:
    headers: dict[str, str] = {}

    for key, value in server.items():
        if not isinstance(key, str) or not isinstance(value, str):
            continue

        if key.startswith("HTTP_"):
            headers[_php.lower(key[5:].replace("_", "-"))] = value
        elif key in {"CONTENT_TYPE", "CONTENT_LENGTH"}:
            headers[_php.lower(key.replace("_", "-"))] = value

    return headers


def _pairs(headers: object) -> list[tuple[str, str]]:
    """ASGI headers, ``[(name, value), ...]`` as bytes, decoded as latin-1."""
    pairs: list[tuple[str, str]] = []

    if not isinstance(headers, Iterable):
        return pairs

    for pair in headers:
        if (
            isinstance(pair, list | tuple)
            and len(pair) == 2
            and isinstance(pair[0], bytes)
            and isinstance(pair[1], bytes)
        ):
            pairs.append((pair[0].decode("latin-1"), pair[1].decode("latin-1")))

    return pairs


def _raw(target: bytes) -> str:
    """A raw request target as text: ASCII as sent, every other byte percent-encoded.

    PHP compares bytes, so a path sent raw and the same path sent
    percent-encoded decode alike. Encoding the bytes outside ASCII keeps
    that in Python, where decoding reads %XX escapes as UTF-8.
    """
    return quote(target, safe=_ASCII)


def _path(uri: str) -> str:
    path = uri.split("#", 1)[0].split("?", 1)[0]

    if path and not path.startswith("/"):
        # Absolute-form request target: http://example.com/path
        parsed = _url_path(path)
        path = "/" if parsed is None else parsed

    return path


def _url_path(url: str) -> str | None:
    """PHP's ``parse_url($url, PHP_URL_PATH)`` for a target without "?" or "#".

    The path, or None when PHP finds none or refuses the URL (a port out of
    range, an empty host). Follows php_url_parse_ex2() step by step, so
    that a malformed or authority-form target ("example.com:80/x",
    "http:///x") gives the path PHP inspects. Control characters in the
    path become "_", as PHP replaces them.
    """
    path = _parse_url_path(url)
    return None if path is None else path.translate(_CONTROL_TO_UNDERSCORE)


def _parse_url_path(url: str) -> str | None:
    colon = url.find(":")
    has_scheme = colon > 0 and set(url[:colon]) <= _SCHEME

    if colon == 0 or (colon > 0 and not has_scheme and colon + 1 < len(url)):
        return _port_and_path(url, 0, colon)

    if has_scheme:
        return _after_scheme(url, colon)

    return _host_and_path(url, 2) if url.startswith("//") else url


def _after_scheme(url: str, colon: int) -> str | None:
    """The path of a URL whose scheme (or host, "example.com:80") ends at ``colon``."""
    rest = url[colon + 1 :]

    if not rest:
        return None  # only a scheme

    if not rest.startswith("/"):
        # "example.com:80/x" is a host and a port, "mailto:x" a scheme and a path.
        end = colon + 1
        while end < len(url) and url[end] in _DIGITS:
            end += 1
        if (end == len(url) or url[end] == "/") and end - colon < 7:
            return _port_and_path(url, 0, colon)
        return rest

    if not rest.startswith("//"):
        return rest

    start = colon + 3
    if _php.lower(url[:colon]) == "file" and url.startswith("/", start):
        # file:///c:/dir/file.txt, a Windows drive letter
        if colon + 5 < len(url) and url[colon + 5] == ":":
            start = colon + 4
        return url[start:]

    return _host_and_path(url, start)


def _port_and_path(url: str, start: int, colon: int) -> str | None:
    """parse_url()'s parse_port step: a port right after ``colon``, then the host."""
    digits = colon + 1
    end = digits
    while end < len(url) and end - digits < 6 and url[end] in _DIGITS:
        end += 1

    if 0 < end - digits < 6 and (end == len(url) or url[end] == "/"):
        port = int(url[digits:end])
        if port > 65535:
            return None
        if url.startswith("//", start):
            start += 2
        return _host_and_path(url, start, port_found=port != 0)

    if digits == end == len(url):
        return None

    if url.startswith("//", start):
        return _host_and_path(url, start + 2)

    return url[start:]


def _host_and_path(url: str, start: int, port_found: bool = False) -> str | None:
    """parse_url()'s parse_host step: user info, host and port, then the path."""
    end = url.find("/", start)
    if end < 0:
        end = len(url)

    at = url.rfind("@", start, end)
    if at >= 0:
        start = at + 1

    if start < len(url) and url[start] == "[" and url[end - 1] == "]":
        port_colon = -1  # an IPv6 address
    else:
        port_colon = url.rfind(":", start, end)

    host_end = end
    if port_colon >= 0:
        host_end = port_colon
        port = url[port_colon + 1 : end]
        if not port_found and port:
            number = None if len(port) > 5 else _strtol(port)
            if number is None or not 0 <= number <= 65535:
                return None

    if host_end - start < 1 or end == len(url):
        return None  # no host, or no path

    return url[end:]


def _strtol(digits: str) -> int | None:
    """C's strtol() in base 10, or None when no digit is read."""
    match = re.match(r"[ \t\n\v\f\r]*([+-]?[0-9]+)", digits)
    return None if match is None else int(match[1])


def _string(values: Mapping[Any, object], key: str) -> str:
    value = values.get(key, "")
    return value if isinstance(value, str) else ""
