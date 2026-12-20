"""The record of what the firewall did to whom."""

from datetime import datetime
from typing import Protocol

from shieldon.logs.log_entry import LogEntry
from shieldon.logs.log_query import LogQuery


class LogRepository(Protocol):
    """The record of what the firewall did to whom (2.x action logs).

    Entries are written by deferred listeners, never on the request path.
    """

    def append(self, entry: LogEntry) -> None: ...

    def query(self, query: LogQuery) -> list[LogEntry]:
        """Entries matching the query, newest first, with their ids."""

    def count(self, query: LogQuery) -> int:
        """The number of entries matching the query, ignoring its limit and offset."""

    def prune(self, cutoff: datetime) -> int:
        """Delete every entry that occurred before ``cutoff``. Return how many were deleted."""
