"""A LogRepository that lives in the current process."""

import threading
from datetime import datetime
from typing import final

from shieldon.clock.timestamp import Timestamp
from shieldon.logs.log_entry import LogEntry
from shieldon.logs.log_query import LogQuery


@final
class InMemoryLogRepository:
    """A ``LogRepository`` that lives in the current process. Meant for tests.

    Every method holds a lock, so the threads of one process can share it.
    """

    def __init__(self) -> None:
        # Entries by id, oldest first.
        self._entries: dict[int, LogEntry] = {}
        self._next_id = 1
        self._lock = threading.Lock()

    def append(self, entry: LogEntry) -> None:
        with self._lock:
            entry_id = self._next_id
            self._next_id += 1
            self._entries[entry_id] = entry.with_id(entry_id)

    def query(self, query: LogQuery) -> list[LogEntry]:
        with self._lock:
            matches = sorted(
                self._matching(query),
                key=lambda entry: (Timestamp.of(entry.occurred_at), entry.id),
                reverse=True,
            )

            return matches[query.offset : query.offset + query.limit]

    def count(self, query: LogQuery) -> int:
        with self._lock:
            return len(self._matching(query))

    def prune(self, cutoff: datetime) -> int:
        with self._lock:
            before = len(self._entries)
            limit = Timestamp.of(cutoff)
            self._entries = {
                entry_id: entry
                for entry_id, entry in self._entries.items()
                if Timestamp.of(entry.occurred_at) >= limit
            }

            return before - len(self._entries)

    def _matching(self, query: LogQuery) -> list[LogEntry]:
        return [entry for entry in self._entries.values() if query.matches(entry)]
