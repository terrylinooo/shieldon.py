"""A LogRepository in a SQL database."""

from collections.abc import Mapping
from datetime import datetime
from typing import Final, final

from shieldon.clock.timestamp import Timestamp
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.logs.log_entry import LogEntry
from shieldon.logs.log_query import LogQuery
from shieldon.storage.sql.database import Database

_COLUMNS: Final = (
    "ip",
    "action",
    "reason",
    "detail",
    "method",
    "path",
    "user_agent",
    "occurred_at",
)


@final
class SqlLogRepository:
    """A ``LogRepository`` in a SQL database (PHP: PdoLogRepository)."""

    __slots__ = ("_db",)

    def __init__(self, db: Database) -> None:
        self._db = db

    def append(self, entry: LogEntry) -> None:
        self._db.run(
            f"INSERT INTO {self._table()} ({', '.join(_COLUMNS)})"
            f" VALUES ({', '.join('?' for _ in _COLUMNS)})",
            (
                entry.ip,
                entry.action.value,
                None if entry.reason is None else entry.reason.value,
                entry.detail,
                entry.method,
                entry.path,
                entry.user_agent,
                Timestamp.of(entry.occurred_at),
            ),
        )

    def query(self, query: LogQuery) -> list[LogEntry]:
        where, params = _filter(query)

        rows = self._db.rows(
            f"SELECT id, {', '.join(_COLUMNS)} FROM {self._table()} WHERE {where}"
            f" ORDER BY occurred_at DESC, id DESC LIMIT {int(query.limit)}"
            f" OFFSET {int(query.offset)}",
            params,
        )

        return [_entry(row) for row in rows]

    def count(self, query: LogQuery) -> int:
        where, params = _filter(query)

        return Database.int_of(
            self._db.value(f"SELECT COUNT(*) FROM {self._table()} WHERE {where}", params)
        )

    def prune(self, cutoff: datetime) -> int:
        return self._db.run(
            f"DELETE FROM {self._table()} WHERE occurred_at < ?", (Timestamp.of(cutoff),)
        )

    def _table(self) -> str:
        return self._db.table("logs")


def _filter(query: LogQuery) -> tuple[str, list[int | str]]:
    conditions = ["1 = 1"]
    params: list[int | str] = []

    for condition, value in (
        ("ip = ?", query.ip),
        ("action = ?", None if query.action is None else query.action.value),
        ("reason = ?", None if query.reason is None else query.reason.value),
        ("occurred_at >= ?", None if query.since is None else Timestamp.of(query.since)),
        ("occurred_at < ?", None if query.until is None else Timestamp.of(query.until)),
    ):
        if value is not None:
            conditions.append(condition)
            params.append(value)

    return " AND ".join(conditions), params


def _entry(row: Mapping[str, object]) -> LogEntry:
    def text(column: str) -> str:
        value = row[column]
        return value if isinstance(value, str) else "" if value is None else str(value)

    return LogEntry(
        text("ip"),
        Action(text("action")),
        None if row["reason"] is None else Reason(text("reason")),
        Timestamp.at(Database.int_of(row["occurred_at"])),
        None if row["detail"] is None else text("detail"),
        text("method"),
        text("path"),
        text("user_agent"),
        Database.int_of(row["id"]),
    )
