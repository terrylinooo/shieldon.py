"""A SessionStore in any key-value cache."""

import hashlib
import re
from typing import Final, final

from shieldon.contracts.cache import Cache
from shieldon.panel.sessions.panel_session import PanelSession

_PREFIX: Final = re.compile(r"[A-Za-z0-9_.]{0,16}")


@final
class CacheSessionStore:
    """A ``SessionStore`` in any ``Cache`` (Redis, Memcached... through an adapter of yours).

    Every process that uses the same cache sees each session, as with
    ``SqlSessionStore``. Each session is one entry, its JSON, kept until
    its ``expires_at`` (the TTL), so the cache drops ended sessions itself;
    the expiry is also checked on reading, since a cache may keep an entry
    a little longer. A cache may evict an entry early: that session then
    ends, as a sign-out would.

    The cache key is the prefix and the first 40 hex digits of a SHA-256
    of the session's key (itself an HMAC of the cookie's id), within the
    characters and 64 bytes every cache accepts.
    """

    __slots__ = ("_cache", "_prefix")

    def __init__(self, cache: Cache, prefix: str = "shieldon.") -> None:
        """Raise ValueError for a prefix longer than 16 or with characters but [A-Za-z0-9_.]."""
        if _PREFIX.fullmatch(prefix) is None:
            msg = f'The cache key prefix must be up to 16 of [A-Za-z0-9_.], "{prefix}" given.'
            raise ValueError(msg)

        self._cache = cache
        self._prefix = prefix

    def read(self, key: str, now: int) -> PanelSession | None:
        stored = self._cache.get(self._key(key))
        session = PanelSession.from_json(stored) if isinstance(stored, str) else None

        return session if session is not None and session.expires_at > now else None

    def write(self, key: str, session: PanelSession, now: int) -> None:
        self._cache.set(self._key(key), session.to_json(), max(1, session.expires_at - now))

    def delete(self, key: str) -> None:
        self._cache.delete(self._key(key))

    def _key(self, key: str) -> str:
        return f"{self._prefix}s.{hashlib.sha256(key.encode()).hexdigest()[:40]}"
