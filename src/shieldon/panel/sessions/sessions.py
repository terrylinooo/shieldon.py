"""Opens, keeps and renews the admin panel's sessions."""

import hashlib
import hmac
import re
import secrets
from dataclasses import replace
from typing import Final, final

from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.clock import Clock
from shieldon.panel.sessions.panel_session import PanelSession
from shieldon.panel.sessions.session_store import SessionStore

_ID: Final = re.compile(r"[A-Za-z0-9_-]{43}")


@final
class Sessions:
    """Opens, keeps and renews the admin panel's sessions.

    A session's id is 32 random bytes (43 URL-safe characters), the only
    thing its cookie holds. The store keeps it under the id's HMAC-SHA256
    with the panel's secret key, so a copy of the store lets no one in.
    A session lives ``LIFETIME`` seconds after its last request, the
    framework default of the PHP package (Laravel's 120 minutes); a
    sign-in ends sooner, after ``PanelOptions.session_minutes`` (see
    ``PanelAuth``).
    """

    __slots__ = ("_clock", "_secret", "_store")

    LIFETIME: Final = 7200

    def __init__(self, store: SessionStore, secret_key: str, clock: Clock) -> None:
        self._store = store
        self._secret = secret_key.encode("utf-8")
        self._clock = clock

    def read(self, session_id: str | None) -> PanelSession | None:
        """The session of a cookie's id; None for none, one of another form or one that ended."""
        if session_id is None or _ID.fullmatch(session_id) is None:
            return None

        return self._store.read(self._key(session_id), self._now())

    def start(self) -> tuple[str, PanelSession]:
        """A new session, a guest's, with a new CSRF token; not stored until ``save()``."""
        return _new_id(), PanelSession(_new_token(), self._now() + self.LIFETIME)

    def save(self, session_id: str, session: PanelSession) -> PanelSession:
        """Keep ``session`` for another LIFETIME; the session as kept."""
        now = self._now()
        kept = replace(session, expires_at=now + self.LIFETIME)
        self._store.write(self._key(session_id), kept, now)

        return kept

    def renew(self, session_id: str, session: PanelSession) -> str:
        """Move ``session`` to a new id (on signing in, sudo mode, signing out); the new id.

        The old id is forgotten, so a session id someone learned before
        the change is of no use after it.
        """
        self._store.delete(self._key(session_id))
        renewed = _new_id()
        self.save(renewed, session)

        return renewed

    def end(self, session_id: str) -> None:
        self._store.delete(self._key(session_id))

    @staticmethod
    def new_csrf_token(session: PanelSession) -> PanelSession:
        """``session`` with a new CSRF token (on signing out)."""
        return replace(session, csrf_token=_new_token())

    @staticmethod
    def new_token() -> str:
        """A new CSRF token: 30 random bytes, 40 URL-safe characters."""
        return _new_token()

    def _key(self, session_id: str) -> str:
        return hmac.new(self._secret, session_id.encode("ascii"), hashlib.sha256).hexdigest()

    def _now(self) -> int:
        return Timestamp.of(self._clock.now())


def _new_id() -> str:
    return secrets.token_urlsafe(32)


def _new_token() -> str:
    return secrets.token_urlsafe(30)
