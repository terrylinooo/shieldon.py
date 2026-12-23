"""An AuditLog in memory."""

import threading
from collections import deque
from typing import Final, final

from shieldon.panel.audit import audit_values
from shieldon.panel.audit.audit_entry import AuditEntry
from shieldon.panel.audit.audit_query import AuditQuery
from shieldon.panel.audit.audit_record import AuditRecord


@final
class InMemoryAuditLog:
    """An ``AuditLog`` in memory: the default, for one process and the tests.

    Safe to share between threads; forgotten when the process ends, so a
    site keeps its audit log in the database (``SqlAuditLog``). It keeps
    the last ``limit`` entries recorded and forgets the oldest past them,
    so failed sign-ins from many addresses (each under the sign-in rate
    limit) cannot grow the process's memory without end.
    """

    __slots__ = ("_entries", "_lock", "_next_id")

    DEFAULT_LIMIT: Final = 10_000

    def __init__(self, limit: int = DEFAULT_LIMIT) -> None:
        """Raise ValueError when ``limit`` is below 1."""
        if limit < 1:
            msg = f"The audit log keeps at least one entry, {limit} given."
            raise ValueError(msg)

        self._entries: deque[AuditEntry] = deque(maxlen=limit)
        self._next_id = 1
        self._lock = threading.Lock()

    def record(self, record: AuditRecord) -> None:
        with self._lock:
            self._entries.append(audit_values.entry(self._next_id, record))
            self._next_id += 1

    def query(self, query: AuditQuery) -> list[AuditEntry]:
        found = self._matching(query)

        return found[query.offset : query.offset + query.limit]

    def count(self, query: AuditQuery) -> int:
        return len(self._matching(query))

    def prune(self, before: int) -> int:
        with self._lock:
            kept = [entry for entry in self._entries if entry.created_at >= before]
            pruned = len(self._entries) - len(kept)
            self._entries = deque(kept, maxlen=self._entries.maxlen)

        return pruned

    def _matching(self, query: AuditQuery) -> list[AuditEntry]:
        with self._lock:
            found = [entry for entry in self._entries if audit_values.matches(entry, query)]

        return sorted(found, key=lambda entry: (entry.created_at, entry.id), reverse=True)
