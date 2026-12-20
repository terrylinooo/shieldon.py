"""Short-lived state for behaviour filters."""

from typing import Protocol


class CounterStore(Protocol):
    """Short-lived state for behaviour filters.

    Keys and pool names are built by Shieldon from a fixed prefix, numbers
    and IP addresses, so they only contain ``[A-Za-z0-9_.:/-]``; a store
    that needs a narrower alphabet must map them itself. Members (session
    ids) may contain any characters.

    A store for production keeps every method atomic and, where the backend
    allows, one round trip, so a filter costs at most one atomic write per
    counter per request (Redis INCR + EXPIRE, cache add + increment, an
    UPSERT). ``touch()`` orders members by when they joined but expires them
    by when they were last seen; in Redis that is one Lua script over two
    sorted sets (join time, last seen); in SQL a few single-row statements
    per member, each atomic on its own. Concurrent touches of the same
    member stay correct; while other members join or leave at the same
    moment, a position may be off by one until the next touch.

    Every request that can trip a limit must see the same store. A store
    kept in one process is not shared by the workers of another.
    """

    def increment(self, key: str, ttl: int) -> int:
        """Atomically add one to a counter and return the new value.

        A missing or expired counter starts from zero and lives for at least
        ``ttl`` seconds from its creation. Callers put the time window in the
        key, so a store may extend the expiry without changing the result.
        """

    def get(self, key: str) -> int:
        """The current value of a counter, or zero when it is missing or expired."""

    def forget(self, key: str) -> None:
        """Delete a counter. Deleting a missing counter is not an error."""

    def touch(self, pool: str, member: str, ttl: int) -> int:
        """Mark ``member`` as present in ``pool`` and return its 1-based position.

        The position is among the members present, ordered by when they
        joined. A member that has not been touched for more than ``ttl``
        seconds leaves the pool; when it comes back it joins at the end.
        """

    def forget_pool(self, pool: str) -> None:
        """Remove every member of a pool, so each joins it anew on its next ``touch()``.

        Forgetting a missing pool is not an error.
        """
