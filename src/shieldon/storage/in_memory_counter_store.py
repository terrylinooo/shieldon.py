"""A CounterStore that lives in the current process."""

import threading
from typing import Final, final

from shieldon.clock.system_clock import SystemClock
from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.clock import Clock
from shieldon.storage.pool import Pool

_SWEEP_EVERY: Final = 1000


@final
class InMemoryCounterStore:
    """A ``CounterStore`` that lives in the current process.

    Good for tests and for a server with a single worker process, threaded
    or not: every method holds a lock, so the threads of one process (a
    threaded WSGI server, the ASGI adapter's ``asyncio.to_thread()``) can
    share it and ``increment()`` stays atomic. Every worker process has its
    own, so behind several workers the filters count each worker's share
    only; use a shared store there.

    Expired counters are dropped when read and swept every 1000 writes, so
    memory stays bounded by the number of active visitors. ``touch()`` walks
    the whole pool, which is fine in memory but not a model for a shared
    store.
    """

    def __init__(self, clock: Clock | None = None) -> None:
        self._clock: Clock = clock if clock is not None else SystemClock()
        # key => (value, expires)
        self._counters: dict[str, tuple[int, int]] = {}
        # Members in the order they joined, mapped to when they were last seen.
        self._pools: dict[str, dict[str, int]] = {}
        # The TTL each pool was last touched with, for sweeping.
        self._pool_ttls: dict[str, int] = {}
        self._writes = 0
        self._lock = threading.Lock()

    def increment(self, key: str, ttl: int) -> int:
        _check_ttl(ttl)

        with self._lock:
            return self._increment(key, ttl)

    def get(self, key: str) -> int:
        with self._lock:
            return self._get(key)

    def forget(self, key: str) -> None:
        with self._lock:
            self._counters.pop(key, None)

    def touch(self, pool: str, member: str, ttl: int) -> int:
        _check_ttl(ttl)

        with self._lock:
            return self._touch(pool, member, ttl)

    def forget_pool(self, pool: str) -> None:
        with self._lock:
            self._pools.pop(pool, None)
            self._pool_ttls.pop(pool, None)

    def _increment(self, key: str, ttl: int) -> int:
        now = self._now()
        self._count_write(now)
        value, expires = self._counters.get(key, (0, 0))

        if key not in self._counters or expires <= now:
            value, expires = 0, now + ttl

        self._counters[key] = (value + 1, expires)

        return value + 1

    def _get(self, key: str) -> int:
        counter = self._counters.get(key)

        if counter is None:
            return 0

        if counter[1] <= self._now():
            del self._counters[key]
            return 0

        return counter[0]

    def _touch(self, pool: str, member: str, ttl: int) -> int:
        now = self._now()
        self._count_write(now)
        members, position = Pool.touch(self._pools.get(pool, {}), member, now, ttl)
        self._pools[pool] = members
        self._pool_ttls[pool] = ttl

        return position

    def _count_write(self, now: int) -> None:
        self._writes += 1

        if self._writes % _SWEEP_EVERY == 0:
            self._sweep(now)

    def _sweep(self, now: int) -> None:
        self._counters = {
            key: counter for key, counter in self._counters.items() if counter[1] > now
        }

        for pool, members in list(self._pools.items()):
            ttl = self._pool_ttls[pool]
            alive = {member: seen for member, seen in members.items() if now - seen <= ttl}

            if alive:
                self._pools[pool] = alive
            else:
                del self._pools[pool], self._pool_ttls[pool]

    def _now(self) -> int:
        return Timestamp.of(self._clock.now())


def _check_ttl(ttl: int) -> None:
    if ttl < 1:
        msg = f"The TTL must be at least one second, {ttl} given."
        raise ValueError(msg)
