"""A LimitStore in a SQL database."""

from typing import Final, final

from shieldon.enums.dialect import Dialect
from shieldon.panel.storage.panel_schema import PANEL_TABLES
from shieldon.storage.sql.database import Database


@final
class SqlLimitStore:
    """A ``LimitStore`` in the ``panel_limits`` table of ``PanelSchema``.

    For a server with several processes, which must all count together.
    Each hit is one atomic upsert (a new window when the old one ended),
    read back in the same transaction: the upsert holds the row's lock
    until the commit, so the read sees exactly its result, and two
    processes taking the first hit on a key at once both count. Counters
    whose window ended are skipped when read and deleted at most once a
    minute per store, by ``prune()``, which a scheduled job may also call.
    """

    __slots__ = ("_db", "_pruned_at")

    PRUNE_SECONDS: Final = 60

    def __init__(self, db: Database) -> None:
        self._db = db
        self._pruned_at: int | None = None

    def hit(self, key: str, decay: int, now: int) -> int:
        if self._pruned_at is None or now - self._pruned_at >= self.PRUNE_SECONDS:
            self._pruned_at = now
            self.prune(now)

        table = self._table()
        params = (key, now + decay, now, now)

        if self._db.dialect is Dialect.MY_SQL:
            # MySQL assigns left to right: hits is set while reset_at is
            # still the old one. VALUES(col): see Dialect.upsert().
            upsert = (
                f"INSERT INTO {table} (id, hits, reset_at) VALUES (?, 1, ?)"
                " ON DUPLICATE KEY UPDATE"
                " hits = IF(reset_at <= ?, 1, hits + 1),"
                " reset_at = IF(reset_at <= ?, VALUES(reset_at), reset_at)"
            )
        else:
            # Unqualified columns in DO UPDATE are ambiguous, so qualify them.
            upsert = (
                f"INSERT INTO {table} (id, hits, reset_at) VALUES (?, 1, ?)"
                f" ON CONFLICT (id) DO UPDATE SET"
                f" hits = CASE WHEN {table}.reset_at <= ? THEN 1 ELSE {table}.hits + 1 END,"
                f" reset_at = CASE WHEN {table}.reset_at <= ?"
                f" THEN excluded.reset_at ELSE {table}.reset_at END"
            )

        def hit() -> object:
            self._db.run(upsert, params)

            return self._db.value(f"SELECT hits FROM {table} WHERE id = ?", (key,))

        return Database.int_of(self._db.atomically(hit))

    def read(self, key: str, now: int) -> tuple[int, int] | None:
        rows = self._db.rows(
            f"SELECT hits, reset_at FROM {self._table()} WHERE id = ? AND reset_at > ?", (key, now)
        )

        if not rows:
            return None

        return Database.int_of(rows[0]["hits"]), Database.int_of(rows[0]["reset_at"])

    def clear(self, key: str) -> None:
        self._db.run(f"DELETE FROM {self._table()} WHERE id = ?", (key,))

    def prune(self, now: int) -> int:
        """Delete the counters whose window ended by ``now``; return how many."""
        return self._db.run(f"DELETE FROM {self._table()} WHERE reset_at <= ?", (now,))

    def _table(self) -> str:
        return self._db.table("panel_limits", PANEL_TABLES)
