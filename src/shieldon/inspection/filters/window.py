"""A fixed time window aligned to the Unix epoch, counted in a CounterStore."""

from typing import final

from shieldon import _php
from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.clock import Clock
from shieldon.contracts.counter_store import CounterStore


@final
class Window:
    """A fixed time window aligned to the Unix epoch, counted in a CounterStore.

    The window number is part of the key, so each window starts from zero
    whether or not the store has expired the previous counter yet.

    Internal: not part of the public API.
    """

    def __init__(self, counters: CounterStore, clock: Clock, seconds: int) -> None:
        """Raise ValueError when ``seconds`` is below one."""
        if seconds < 1:
            msg = f"A window must last at least one second, {seconds} given."
            raise ValueError(msg)

        self._counters = counters
        self._clock = clock
        self.seconds = seconds

    def hit(self, name: str, subject: str) -> tuple[int, int]:
        """Count one hit for ``subject``.

        Returns the hits so far in this window and the seconds until the
        window closes.
        """
        now = Timestamp.of(self._clock.now())
        index = _php.intdiv(now, self.seconds)
        hits = self._counters.increment(self._key(name, subject, index), self.seconds)

        return hits, (index + 1) * self.seconds - now

    def forget(self, name: str, subject: str) -> None:
        """Start the count of ``subject`` in the current window over."""
        index = _php.intdiv(Timestamp.of(self._clock.now()), self.seconds)
        self._counters.forget(self._key(name, subject, index))

    def _key(self, name: str, subject: str, index: int) -> str:
        return f"shieldon:{name}:{self.seconds}:{index}:{subject}"
