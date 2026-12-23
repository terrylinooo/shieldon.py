"""Where the admin panel's sessions are kept."""

from typing import Protocol

from shieldon.panel.sessions.panel_session import PanelSession


class SessionStore(Protocol):
    """Where the admin panel's sessions are kept, server-side.

    ``key`` is not the cookie's id but its HMAC (``Sessions``), so the
    store's contents do not let anyone sign in. Times are Unix timestamps.
    """

    def read(self, key: str, now: int) -> PanelSession | None:
        """The session under ``key``; None when there is none or it expired by ``now``."""
        ...

    def write(self, key: str, session: PanelSession, now: int) -> None:
        """Keep ``session`` under ``key`` until its ``expires_at``.

        A store may drop the sessions that expired by ``now`` meanwhile.
        """
        ...

    def delete(self, key: str) -> None: ...
