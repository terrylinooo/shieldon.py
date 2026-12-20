"""A CounterStore in any key-value cache."""

import hashlib
import re
from typing import Final, final

from shieldon._php import utf8_bytes
from shieldon.clock.system_clock import SystemClock
from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.cache import Cache
from shieldon.contracts.clock import Clock
from shieldon.storage.pool import Pool

_PREFIX: Final = re.compile(r"[A-Za-z0-9_.]{0,16}")


@final
class CacheCounterStore:
    """A ``CounterStore`` in any ``Cache`` (PHP: SimpleCacheCounterStore, on PSR-16).

    The ``Cache`` contract has no atomic increment: each update is a read
    followed by a write, so requests racing on the same counter can lose a
    count. Use it where requests for one client rarely overlap, or when no
    better store is at hand; ``SqlCounterStore`` is atomic.

    Only counters and pools live here. Rules, logs and settings must not be
    evicted, which a cache is free to do, so they have no cache store.

    Cache keys are the prefix and the first 40 hex digits of a SHA-256 of
    the Shieldon key, so they stay within the characters and the 64 bytes
    every cache accepts. Pool members are stored as SHA-256 hashes (Pool),
    so session ids never reach the cache.
    """

    __slots__ = ("_cache", "_clock", "_prefix")

    def __init__(self, cache: Cache, clock: Clock | None = None, prefix: str = "shieldon.") -> None:
        """Raise ValueError for a prefix longer than 16 or with characters but [A-Za-z0-9_.]."""
        if _PREFIX.fullmatch(prefix) is None:
            msg = f'The cache key prefix must be up to 16 of [A-Za-z0-9_.], "{prefix}" given.'
            raise ValueError(msg)

        self._cache = cache
        self._clock: Clock = clock if clock is not None else SystemClock()
        self._prefix = prefix

    def increment(self, key: str, ttl: int) -> int:
        _check_ttl(ttl)
        now = self._now()
        cache_key = self._key("c", key)
        value, expires = self._counter(cache_key, now) or (0, now + ttl)
        value += 1

        self._cache.set(cache_key, [value, expires], expires - now)

        return value

    def get(self, key: str) -> int:
        counter = self._counter(self._key("c", key), self._now())

        return 0 if counter is None else counter[0]

    def forget(self, key: str) -> None:
        self._cache.delete(self._key("c", key))

    def touch(self, pool: str, member: str, ttl: int) -> int:
        _check_ttl(ttl)
        now = self._now()
        cache_key = self._key("p", pool)
        stored = self._cache.get(cache_key)

        members, position = Pool.touch(stored if isinstance(stored, dict) else {}, member, now, ttl)

        # One second longer than a member's idle limit, so a member idle
        # exactly ttl is still found, as the contract says.
        self._cache.set(cache_key, members, ttl + 1)

        return position

    def forget_pool(self, pool: str) -> None:
        self._cache.delete(self._key("p", pool))

    def _counter(self, cache_key: str, now: int) -> tuple[int, int] | None:
        """The live value and expiry of a counter, or None when it is missing, expired or corrupt.

        The expiry is checked here as well as by the cache, because a cache
        may round TTLs or keep entries a little longer.
        """
        stored = self._cache.get(cache_key)

        if not isinstance(stored, list | tuple) or len(stored) < 2:
            return None

        value, expires = stored[0], stored[1]

        if type(value) is not int or type(expires) is not int or expires <= now:
            return None

        return value, expires

    def _key(self, kind: str, name: str) -> str:
        digest = hashlib.sha256(utf8_bytes(name)).hexdigest()
        return f"{self._prefix}{kind}.{digest[:40]}"

    def _now(self) -> int:
        return Timestamp.of(self._clock.now())


def _check_ttl(ttl: int) -> None:
    if ttl < 1:
        msg = f"The TTL must be at least one second, {ttl} given."
        raise ValueError(msg)
