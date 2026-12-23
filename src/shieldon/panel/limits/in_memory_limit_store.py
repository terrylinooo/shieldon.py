"""A LimitStore in memory."""

import threading
from typing import Final, final


@final
class InMemoryLimitStore:
    """A ``LimitStore`` in memory: the default, for a server of one process.

    Safe to share between threads. Counters whose window ended are dropped
    at most once a minute.
    """

    __slots__ = ("_counters", "_lock", "_swept_at")

    SWEEP_SECONDS: Final = 60

    def __init__(self) -> None:
        # key => (hits, end of the window)
        self._counters: dict[str, tuple[int, int]] = {}
        self._swept_at: int | None = None
        self._lock = threading.Lock()

    def hit(self, key: str, decay: int, now: int) -> int:
        with self._lock:
            if self._swept_at is None or now - self._swept_at >= self.SWEEP_SECONDS:
                self._counters = {k: c for k, c in self._counters.items() if c[1] > now}
                self._swept_at = now

            hits, reset_at = self._counters.get(key, (0, 0))

            if reset_at <= now:
                hits, reset_at = 0, now + decay

            self._counters[key] = (hits + 1, reset_at)

            return hits + 1

    def read(self, key: str, now: int) -> tuple[int, int] | None:
        with self._lock:
            counter = self._counters.get(key)

            return counter if counter is not None and counter[1] > now else None

    def clear(self, key: str) -> None:
        with self._lock:
            self._counters.pop(key, None)

    def __len__(self) -> int:
        with self._lock:
            return len(self._counters)
