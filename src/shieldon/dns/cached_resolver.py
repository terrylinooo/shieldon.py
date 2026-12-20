"""Caches another resolver's answers."""

import hashlib
from typing import final

from shieldon.contracts.cache import Cache
from shieldon.contracts.hostname_resolver import HostnameResolver
from shieldon.net.hostname import Hostname


@final
class CachedResolver:
    """Caches another resolver's answers in a ``Cache``.

    Negative answers are cached too, so a flood of requests from addresses
    without PTR records does not turn into a flood of DNS queries. They are
    kept for ``negative_ttl`` seconds only: the HostnameResolver contract
    reports a failed lookup (a timeout) the same way as a missing record,
    and a real crawler should not be locked out for the full ``ttl`` by one
    timeout.

    Cache keys are hashes, which keeps them inside the characters every
    cache accepts. They are per address, so the cache alone does not stop a
    client that rotates addresses; TrustedBotRule rations its lookups itself.
    """

    def __init__(
        self,
        resolver: HostnameResolver,
        cache: Cache,
        ttl: int = 3600,
        prefix: str = "shieldon.dns.",
        negative_ttl: int = 300,
    ) -> None:
        """Raise ValueError when a TTL is below one second."""
        if ttl < 1 or negative_ttl < 1:
            msg = "DNS cache TTLs must be at least one second."
            raise ValueError(msg)

        self._resolver = resolver
        self._cache = cache
        self._ttl = ttl
        self._prefix = prefix
        self._negative_ttl = negative_ttl

    def hostname(self, ip: str) -> str | None:
        key = f"{self._prefix}ptr.{_digest(ip)}"
        cached = self._cache.get(key)

        if isinstance(cached, str):
            return cached or None

        hostname = self._resolver.hostname(ip)
        self._cache.set(key, hostname or "", self._negative_ttl if hostname is None else self._ttl)

        return hostname

    def addresses(self, hostname: str) -> list[str]:
        key = f"{self._prefix}addr.{_digest(Hostname.normalize(hostname))}"
        cached = self._cache.get(key)

        if isinstance(cached, list | tuple) and all(isinstance(a, str) for a in cached):
            return [str(address) for address in cached]

        addresses = self._resolver.addresses(hostname)
        self._cache.set(key, addresses, self._ttl if addresses else self._negative_ttl)

        return addresses


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8", "surrogateescape")).hexdigest()[:40]
