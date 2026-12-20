"""Lets one alert of each kind through per window and counts the rest."""

import re
from collections.abc import Iterable
from datetime import datetime
from typing import Final, final

from shieldon import _php
from shieldon.alerts.invalid_alert_setting import InvalidAlertSetting
from shieldon.alerts.suppressed import Suppressed
from shieldon.alerts.throttle_decision import ThrottleDecision
from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.clock import Clock
from shieldon.contracts.counter_store import CounterStore
from shieldon.enums.alert_kind import AlertKind

_SCOPE: Final = re.compile(r"[A-Za-z0-9_.-]+")


@final
class AlertThrottle:
    """Lets one alert of each kind through per window and counts the rest.

    A flood of bans costs one message plus one summary, not one per ban.

    Windows are fixed and aligned to the Unix epoch (10 minutes by default),
    not to the first alert: two alerts on either side of a boundary, such as
    10:09:59 and 10:10:00, are both sent. The first alert of a kind in a
    window is sent; the others are counted. Once the window is over, its
    count is reported once, in a ``Suppressed`` summary: by the first alert
    of a later window, or by ``due()``, which you schedule so a summary also
    goes out when no new alert follows. The counts of every past window
    still waiting are summed into one summary per kind, so a hit never
    brings more than one summary with it. Counts are kept for ``lookback``
    windows after their own (an hour by default), so a late or skipped run
    still finds them; a window older than that, with no alert and no
    ``due()`` since, is dropped unreported. The counts are keyed by the
    window's length too, so changing ``window`` (or ``scope``) starts
    afresh: the summaries still waiting under the old length are dropped
    unreported.

    The counts live in the ``CounterStore``, so every worker sharing the
    store shares the throttle; a store kept in one process throttles only
    that process. Each step is one increment: on a store that increments
    atomically (``SqlCounterStore``, ``InMemoryCounterStore``) two workers
    never both send the first alert of a window or both send one summary.
    On one that reads, then writes (``CacheCounterStore``), they now and then
    may, and a count may come out short. A ban counted by a slow worker
    after its window's summary went out is not reported.
    """

    __slots__ = ("_clock", "_counters", "_lookback", "_scope", "_window")

    DEFAULT_WINDOW: Final = 600
    DEFAULT_LOOKBACK: Final = 6
    DEFAULT_SCOPE: Final = "default"
    # The most past windows a summary may wait in: each is one read of the
    # store per kind when a window's first alert comes and on every due().
    MAX_LOOKBACK: Final = 1000
    # The longest a count may be kept, window times (lookback + 1), in
    # seconds: 366 days.
    MAX_SPAN: Final = 31_622_400

    def __init__(
        self,
        counters: CounterStore,
        clock: Clock,
        window: int = DEFAULT_WINDOW,
        lookback: int = DEFAULT_LOOKBACK,
        scope: str = DEFAULT_SCOPE,
    ) -> None:
        """Raise InvalidAlertSetting for a setting out of bounds.

        ``window`` is the length of a window in seconds, at least one;
        ``lookback`` how many past windows a summary waits in, unclaimed,
        from one to MAX_LOOKBACK; the two together may not keep counts longer
        than MAX_SPAN; ``scope`` (which counts this throttle shares) is made
        of letters, digits, "_", "-" and ".". Strict on purpose: pass
        constants, or validate values that come from a user's settings first.
        """
        if window < 1:
            msg = f"The alert window must last at least one second, {window} given."
            raise InvalidAlertSetting(msg, "window")

        if lookback < 1 or lookback > self.MAX_LOOKBACK:
            msg = (
                f"The alert lookback must be from one to {self.MAX_LOOKBACK} windows, "
                f"{lookback} given."
            )
            raise InvalidAlertSetting(msg, "lookback")

        # Divided rather than multiplied, as PHP does to avoid an overflow.
        if _php.intdiv(self.MAX_SPAN, lookback + 1) < window:
            msg = (
                f"The alert window ({window} seconds) times the lookback plus one "
                f"({lookback + 1}) must not exceed 366 days."
            )
            raise InvalidAlertSetting(msg, "window")

        if _SCOPE.fullmatch(scope) is None:
            msg = 'The alert scope must be made of letters, digits, "_", "-" and ".".'
            raise InvalidAlertSetting(msg, "scope")

        self._counters = counters
        self._clock = clock
        self._window = window
        self._lookback = lookback
        self._scope = scope

    @property
    def window(self) -> int:
        return self._window

    @property
    def lookback(self) -> int:
        return self._lookback

    @property
    def scope(self) -> str:
        return self._scope

    def hit(self, kind: AlertKind) -> ThrottleDecision:
        """Count one alert of ``kind``.

        It is sent when it is the first of its kind in the current window;
        the summary of the earlier windows that are still due comes with it.
        """
        index = self._index()
        first = self._counters.increment(self._key(kind, index), self._ttl()) == 1

        return ThrottleDecision(first, self._claim_all(kind, index) if first else None)

    def due(self, kinds: Iterable[AlertKind]) -> list[Suppressed]:
        """The summaries of past windows that no one has sent yet.

        One per kind that had alerts held back, in the order of ``kinds``.
        Each window is counted once, across every worker; run it at least
        once per window to send them on time.
        """
        index = self._index()
        due: list[Suppressed] = []

        for kind in kinds:
            summary = self._claim_all(kind, index)

            if summary is not None:
                due.append(summary)

        return due

    def _claim_all(self, kind: AlertKind, current: int) -> Suppressed | None:
        """The unclaimed past windows of ``kind`` that held alerts back, summed into one."""
        held = 0
        first: int | None = None
        last = 0

        for index in range(current - self._lookback, current):
            count = self._claim(kind, index)

            if count > 0:
                held += count
                if first is None:
                    first = index
                last = index

        if first is None:
            return None

        now = self._clock.now()

        return Suppressed(
            kind, held, _at(now, first * self._window), _at(now, (last + 1) * self._window)
        )

    def _claim(self, kind: AlertKind, index: int) -> int:
        """How many alerts window ``index`` held back, if no one claimed them yet; else zero."""
        key = self._key(kind, index)
        held = self._counters.get(key) - 1

        if held < 1 or self._counters.increment(f"{key}:summary", self._ttl()) != 1:
            return 0

        return held

    def _index(self) -> int:
        return _php.intdiv(Timestamp.of(self._clock.now()), self._window)

    def _key(self, kind: AlertKind, index: int) -> str:
        return f"shieldon:alert:{self._scope}:{kind.value}:{self._window}:{index}"

    def _ttl(self) -> int:
        """A window's counts are read during the lookback windows after it, so they outlive it."""
        return (self._lookback + 1) * self._window


def _at(now: datetime, timestamp: int) -> datetime:
    """PHP's ``$now->setTimestamp()``: the moment, in the clock's own time zone."""
    return Timestamp.at(timestamp).astimezone(now.tzinfo)
