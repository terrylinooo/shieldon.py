"""Resolves through the operating system's resolver."""

import socket
from collections.abc import Callable, Iterable
from typing import final

from shieldon.net.hostname import Hostname
from shieldon.net.ip_address import IpAddress

# An IP address to its hostname, or None.
Reverse = Callable[[str], str | None]
# A hostname to its A and AAAA addresses, or None.
Forward = Callable[[str], Iterable[object] | None]


@final
class SystemResolver:
    """Resolves through the operating system's resolver.

    Lookups block, and their timeout is the system's (resolv.conf), so wrap
    this in CachedResolver on any real site.

    The two lookups can be replaced, for tests or for a resolver library; by
    default they are ``socket.gethostbyaddr()`` and ``socket.getaddrinfo()``.
    A lookup that raises ``OSError`` (``socket.herror``, ``socket.gaierror``,
    a timeout) or ``UnicodeError`` (a name IDNA cannot encode) finds
    nothing, as the HostnameResolver contract asks.
    """

    def __init__(self, reverse: Reverse | None = None, forward: Forward | None = None) -> None:
        self._reverse = reverse or _gethostbyaddr
        self._forward = forward or _getaddrinfo

    def hostname(self, ip: str) -> str | None:
        # ::ffff:192.0.2.1 is queried as 192.0.2.1. glibc does that by itself,
        # musl (Alpine) asks ip6.arpa and finds nothing.
        canonical = IpAddress.canonical(ip)

        if canonical is None:
            return None

        try:
            hostname = self._reverse(canonical)
        except (OSError, UnicodeError):
            return None

        # gethostbyaddr() may answer with the address itself when there is no PTR record.
        if not isinstance(hostname, str) or hostname == canonical or not _is_hostname(hostname):
            return None

        return Hostname.normalize(hostname)

    def addresses(self, hostname: str) -> list[str]:
        hostname = Hostname.normalize(hostname)

        if not _is_hostname(hostname):
            return []

        try:
            records = self._forward(hostname)
            found = [] if records is None else list(records)
        except (OSError, UnicodeError):
            return []

        addresses: list[str] = []
        for address in found:
            if (
                isinstance(address, str)
                and IpAddress.pack(address) is not None
                and address not in addresses
            ):
                addresses.append(address)

        return addresses


def _gethostbyaddr(ip: str) -> str | None:
    return socket.gethostbyaddr(ip)[0]


def _getaddrinfo(hostname: str) -> list[object]:
    return [
        info[4][0]
        for info in socket.getaddrinfo(hostname, None, proto=socket.IPPROTO_TCP)
        if info[0] in {socket.AF_INET, socket.AF_INET6}
    ]


def _is_hostname(hostname: str) -> bool:
    """PHP's ``filter_var(FILTER_VALIDATE_DOMAIN, FILTER_FLAG_HOSTNAME)``, and not an address.

    Up to 253 characters (one trailing dot not counted), labels of up to 63
    ASCII letters, digits and hyphens, each label starting and ending with a
    letter or digit. A hyphen ends the last label only when a trailing dot
    follows ("foo-." passes, "foo-" does not), as PHP checks the end of the
    string, not of the label.
    """
    return hostname != "" and IpAddress.pack(hostname) is None and _valid_domain(hostname)


def _valid_domain(domain: str) -> bool:
    # PHP refuses a "-" that is the last character of the whole string (its
    # NUL terminator follows), before the trailing dot is set aside.
    last = len(domain) - 1

    if domain.endswith("."):
        domain = domain[:-1]

    if len(domain) > 253 or not domain or not _alnum(domain[0]):
        return False

    label = 1
    for i, char in enumerate(domain):
        if char == ".":
            following = domain[i + 1] if i + 1 < len(domain) else ""
            if following in {".", ""} or not _alnum(domain[i - 1]) or not _alnum(following):
                return False
            label = 1
        else:
            if label > 63 or ((char != "-" or i == last) and not _alnum(char)):
                return False
            label += 1

    return True


def _alnum(char: str) -> bool:
    return char.isascii() and char.isalnum()
