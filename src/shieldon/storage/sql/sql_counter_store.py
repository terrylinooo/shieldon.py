"""A CounterStore in a SQL database."""

import hashlib
from typing import Final, final

from shieldon._php import utf8_bytes
from shieldon.clock.system_clock import SystemClock
from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.clock import Clock
from shieldon.enums.dialect import Dialect
from shieldon.storage.sql.database import Database

_MAX_NAME: Final = 191


@final
class SqlCounterStore:
    """A ``CounterStore`` in a SQL database (PHP: PdoCounterStore).

    Shared by every process that uses the same database. ``increment()`` is
    one atomic upsert: PostgreSQL returns the new value with RETURNING,
    MySQL through LAST_INSERT_ID(expr) on the same connection, SQLite reads
    it back in the upsert's transaction. ``touch()`` is three short
    statements; none of them scans more than the pool it touches.

    On MySQL, ``increment()`` leaves its value as the connection's
    LAST_INSERT_ID(): give the store a connection of its own.

    Members are stored as SHA-256 hashes, so session ids never reach the
    database. Keys and pool names longer than a column are hashed too.
    Expired rows are skipped when read and deleted by ``prune()``, which
    belongs in a scheduled job, not on the request path.
    """

    __slots__ = ("_clock", "_db")

    def __init__(self, db: Database, clock: Clock | None = None) -> None:
        self._db = db
        self._clock: Clock = clock if clock is not None else SystemClock()

    def increment(self, key: str, ttl: int) -> int:
        _check_ttl(ttl)
        now = self._now()
        table = self._db.table("counters")
        params = (_name(key), now + ttl, now, now)

        if self._db.dialect is Dialect.MY_SQL:
            # LAST_INSERT_ID(expr) hands the value to this connection's next
            # LAST_INSERT_ID() call; the transaction keeps the two together
            # when threads share the connection. VALUES(col): see Dialect.upsert().
            def my_sql() -> object:
                self._db.run(
                    f"INSERT INTO {table} (name, value, expires_at)"
                    " VALUES (?, LAST_INSERT_ID(1), ?)"
                    " ON DUPLICATE KEY UPDATE"
                    " value = LAST_INSERT_ID(IF(expires_at <= ?, 1, value + 1)),"
                    " expires_at = IF(expires_at <= ?, VALUES(expires_at), expires_at)",
                    params,
                )
                return self._db.value("SELECT LAST_INSERT_ID()")

            return Database.int_of(self._db.atomically(my_sql))

        # Unqualified columns in DO UPDATE are ambiguous, so qualify them.
        upsert = (
            f"INSERT INTO {table} (name, value, expires_at) VALUES (?, 1, ?)"
            f" ON CONFLICT (name) DO UPDATE SET"
            f" value = CASE WHEN {table}.expires_at <= ? THEN 1 ELSE {table}.value + 1 END,"
            f" expires_at = CASE WHEN {table}.expires_at <= ?"
            f" THEN excluded.expires_at ELSE {table}.expires_at END"
        )

        if self._db.dialect is Dialect.POSTGRE_SQL:
            return Database.int_of(self._db.value(upsert + " RETURNING value", params))

        # SQLite before 3.35 has no RETURNING. The upsert takes the write
        # lock, so the read in the same transaction sees exactly its result.
        def sqlite() -> object:
            self._db.run(upsert, params)
            return self._db.value(f"SELECT value FROM {table} WHERE name = ?", (params[0],))

        return Database.int_of(self._db.atomically(sqlite))

    def get(self, key: str) -> int:
        return Database.int_of(
            self._db.value(
                f"SELECT value FROM {self._db.table('counters')} WHERE name = ? AND expires_at > ?",
                (_name(key), self._now()),
            )
        )

    def forget(self, key: str) -> None:
        self._db.run(f"DELETE FROM {self._db.table('counters')} WHERE name = ?", (_name(key),))

    def touch(self, pool: str, member: str, ttl: int) -> int:
        _check_ttl(ttl)
        now = self._now()
        table = self._db.table("pool_members")
        pool = _name(pool)
        digest = _sha256(member)

        # Three statements, deliberately not one transaction: on MySQL two
        # members joining the same pool would take gap locks on the DELETE
        # and deadlock on the INSERT. Each statement is atomic, so the only
        # race is a position off by one while others join (see CounterStore).
        #
        # A member back after expiring joins at the end: drop its old row,
        # so the upsert below inserts a new one with a new id.
        self._db.run(
            f"DELETE FROM {table} WHERE pool = ? AND member = ? AND seen_at < ?",
            (pool, digest, now - ttl),
        )

        self._db.run(
            self._db.dialect.upsert(
                table,
                ["pool", "member", "seen_at", "expires_at"],
                ["pool", "member"],
                ["seen_at", "expires_at"],
            ),
            (pool, digest, now, now + ttl),
        )

        # Ids grow with arrival, so the position is the number of members
        # still present that arrived no later than this one.
        return Database.int_of(
            self._db.value(
                f"SELECT COUNT(*) FROM {table} WHERE pool = ? AND seen_at >= ?"
                f" AND id <= (SELECT id FROM {table} WHERE pool = ? AND member = ?)",
                (pool, now - ttl, pool, digest),
            )
        )

    def forget_pool(self, pool: str) -> None:
        self._db.run(
            f"DELETE FROM {self._db.table('pool_members')} WHERE pool = ?",
            (_name(pool),),
        )

    def prune(self) -> int:
        """Delete expired counters and pool members; return how many rows were deleted.

        A pool member expires ``ttl`` seconds after its last touch.
        """
        now = self._now()

        return self._db.run(
            f"DELETE FROM {self._db.table('counters')} WHERE expires_at <= ?",
            (now,),
        ) + self._db.run(
            f"DELETE FROM {self._db.table('pool_members')} WHERE expires_at < ?",
            (now,),
        )

    def _now(self) -> int:
        return Timestamp.of(self._clock.now())


def _sha256(text: str) -> str:
    return hashlib.sha256(utf8_bytes(text)).hexdigest()


def _name(name: str) -> str:
    """``name``, or its hash when it is longer than the column, in UTF-8 bytes."""
    if len(utf8_bytes(name)) > _MAX_NAME:
        return "sha256:" + _sha256(name)
    return name


def _check_ttl(ttl: int) -> None:
    if ttl < 1:
        msg = f"The TTL must be at least one second, {ttl} given."
        raise ValueError(msg)
