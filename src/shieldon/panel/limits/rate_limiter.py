"""Counts attempts against limits: Laravel's RateLimiter, over a LimitStore."""

import hashlib
from typing import final

from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.clock import Clock
from shieldon.panel.limits.limit_store import LimitStore


@final
class RateLimiter:
    """Counts attempts against limits, as Laravel's ``RateLimiter`` does.

    A key's window opens at its first hit and lasts the hit's ``decay``;
    past ``max`` hits in it, ``too_many()`` holds until it ends. Keys are
    kept as their SHA-256, so the store never holds an address or a
    username.
    """

    __slots__ = ("_clock", "_store")

    def __init__(self, store: LimitStore, clock: Clock) -> None:
        self._store = store
        self._clock = clock

    def too_many(self, key: str, max_attempts: int) -> bool:
        return self.attempts(key) >= max_attempts

    def attempts(self, key: str) -> int:
        counter = self._store.read(_key(key), self._now())

        return 0 if counter is None else counter[0]

    def available_in(self, key: str) -> int:
        """Seconds until the key's window ends; 0 when it has none."""
        now = self._now()
        counter = self._store.read(_key(key), now)

        return 0 if counter is None else counter[1] - now

    def hit(self, key: str, decay: int) -> int:
        return self._store.hit(_key(key), decay, self._now())

    def clear(self, key: str) -> None:
        self._store.clear(_key(key))

    def _now(self) -> int:
        return Timestamp.of(self._clock.now())


def _key(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8", "surrogateescape")).hexdigest()
