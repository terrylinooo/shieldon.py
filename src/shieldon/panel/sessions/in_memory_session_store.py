"""A SessionStore in memory."""

import threading
from typing import Final, final

from shieldon.panel.sessions.panel_session import PanelSession


@final
class InMemorySessionStore:
    """A ``SessionStore`` in memory: the default.

    Sessions end when the process does, and are not shared between the
    processes of a server that runs several; use ``SqlSessionStore`` then.
    Safe to share between threads.

    Every page a guest opens starts a session, so the store is bounded: it
    drops the expired sessions at most once a minute (not on every write),
    and past ``limit`` sessions it forgets the guest session written
    longest ago, or the oldest signed-in one when no guest is left. A flood
    of guests then pushes out other guests, not the signed-in. A public
    site puts the firewall or a rate limit in front of the panel all the
    same.
    """

    __slots__ = ("_guests", "_limit", "_lock", "_sessions", "_swept_at")

    DEFAULT_LIMIT: Final = 10_000
    SWEEP_SECONDS: Final = 60

    def __init__(self, limit: int = DEFAULT_LIMIT) -> None:
        """Raise ValueError when ``limit`` is below 1."""
        if limit < 1:
            msg = f"The store keeps at least one session, {limit} given."
            raise ValueError(msg)

        # Both in the order written: the first is the one written longest ago.
        self._sessions: dict[str, PanelSession] = {}
        self._guests: dict[str, None] = {}
        self._limit = limit
        self._swept_at: int | None = None
        self._lock = threading.Lock()

    def read(self, key: str, now: int) -> PanelSession | None:
        with self._lock:
            session = self._sessions.get(key)

            return session if session is not None and session.expires_at > now else None

    def write(self, key: str, session: PanelSession, now: int) -> None:
        with self._lock:
            if self._swept_at is None or now - self._swept_at >= self.SWEEP_SECONDS:
                self._sweep(now)

            self._forget(key)

            if len(self._sessions) >= self._limit:
                oldest = next(iter(self._guests)) if self._guests else next(iter(self._sessions))
                self._forget(oldest)

            self._sessions[key] = session

            if session.sign_in is None:
                self._guests[key] = None

    def delete(self, key: str) -> None:
        with self._lock:
            self._forget(key)

    def __len__(self) -> int:
        with self._lock:
            return len(self._sessions)

    def _sweep(self, now: int) -> None:
        for expired in [k for k, kept in self._sessions.items() if kept.expires_at <= now]:
            self._forget(expired)

        self._swept_at = now

    def _forget(self, key: str) -> None:
        self._sessions.pop(key, None)
        self._guests.pop(key, None)
