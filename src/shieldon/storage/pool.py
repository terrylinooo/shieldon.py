"""The pool arithmetic of ``CounterStore.touch()``."""

import hashlib
from collections.abc import Mapping
from typing import final

from shieldon._php import utf8_bytes


@final
class Pool:
    """The pool arithmetic of ``CounterStore.touch()``.

    For stores that keep a pool as one mapping of members, in the order they
    joined, to when they were last seen. Members are kept as SHA-256 hashes
    of the ids given, so the session ids of a session limit never reach the
    cache, as the SQL counter store never writes them to its database.

    Public API for store implementations (Shieldon's own and third-party
    ones), covered by semantic versioning.
    """

    @staticmethod
    def touch(
        members: Mapping[str, object], member: str, now: int, ttl: int
    ) -> tuple[dict[str, int], int]:
        """Drop members idle over ``ttl`` and mark ``member`` (by its hash) as seen at ``now``.

        Returns the updated pool with ``member``'s 1-based position. Entries
        that are not timestamps (a corrupt cache entry) are dropped.
        """
        digest = hashlib.sha256(utf8_bytes(member)).hexdigest()
        kept: dict[str, int] = {}
        position = 0
        found = 0

        for key, seen in members.items():
            if not isinstance(seen, int) or isinstance(seen, bool) or now - seen > ttl:
                continue

            kept[key] = seen
            position += 1

            if key == digest:
                found = position

        # Updating an existing key keeps its place, so order stays by arrival.
        kept[digest] = now

        return kept, found if found > 0 else position + 1
