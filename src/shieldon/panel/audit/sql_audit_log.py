"""An AuditLog in a SQL database."""

import sqlite3
from typing import Final, final

from shieldon.contracts.sql_connection import SqlValue
from shieldon.enums.dialect import Dialect
from shieldon.panel.audit import audit_values
from shieldon.panel.audit.audit_entry import AuditEntry
from shieldon.panel.audit.audit_query import AuditQuery
from shieldon.panel.audit.audit_record import AuditActor, AuditRecord
from shieldon.panel.storage.panel_schema import PANEL_TABLES
from shieldon.storage.sql.database import Database

_COLUMNS: Final = (
    "actor_type",
    "actor_id",
    "actor_name",
    "event",
    "resource",
    "target",
    "before_json",
    "after_json",
    "ip",
    "user_agent",
    "created_at",
)

# SQLite's own LOWER() folds ASCII letters only; this one folds as
# str.lower() does, as MySQL's and PostgreSQL's LOWER() and InMemoryAuditLog.
_SQLITE_LOWER: Final = "shieldon_lower"


@final
class SqlAuditLog:
    """An ``AuditLog`` in the ``panel_audit`` table of ``PanelSchema`` (PHP: Storage\\AuditStore).

    ``before`` and ``after`` are kept as JSON in ``before_json`` and
    ``after_json``, the columns the TypeScript and Go ports' table has. The actor filter matches
    part of the name in any case, as text: ``%`` and ``_`` in it are
    escaped, with an escape character every database takes. On a
    ``sqlite3`` connection the name is folded by a function this class
    registers (``shieldon_lower``), as ``str.lower()`` folds it, since
    SQLite's ``LOWER()`` folds ASCII letters only: "ÁDA" is found as "áda"
    in every database.
    """

    __slots__ = ("_db", "_lower")

    def __init__(self, db: Database) -> None:
        self._db = db
        self._lower = "LOWER"
        connection = db.connection

        if db.dialect is Dialect.SQLITE and isinstance(connection, sqlite3.Connection):
            connection.create_function(_SQLITE_LOWER, 1, _lower, deterministic=True)
            self._lower = _SQLITE_LOWER

    def record(self, record: AuditRecord) -> None:
        entry = audit_values.entry(0, record)
        self._db.run(
            f"INSERT INTO {self._table()} ({', '.join(_COLUMNS)})"
            f" VALUES ({', '.join('?' for _ in _COLUMNS)})",
            (
                entry.actor.type.value,
                entry.actor.id,
                entry.actor.name,
                entry.event,
                entry.resource,
                entry.target,
                audit_values.encode(entry.before),
                audit_values.encode(entry.after),
                entry.ip,
                entry.user_agent,
                entry.created_at,
            ),
        )

    def query(self, query: AuditQuery) -> list[AuditEntry]:
        where, params = self._filter(query)
        rows = self._db.rows(
            f"SELECT id, {', '.join(_COLUMNS)} FROM {self._table()}"
            f" WHERE {where} ORDER BY created_at DESC, id DESC"
            f" LIMIT {int(query.limit)} OFFSET {int(query.offset)}",
            params,
        )

        return [_entry(row) for row in rows]

    def count(self, query: AuditQuery) -> int:
        where, params = self._filter(query)

        return Database.int_of(
            self._db.value(f"SELECT COUNT(*) FROM {self._table()} WHERE {where}", params)
        )

    def prune(self, before: int) -> int:
        return self._db.run(f"DELETE FROM {self._table()} WHERE created_at < ?", (before,))

    def _filter(self, query: AuditQuery) -> tuple[str, list[SqlValue]]:
        where = ["1 = 1"]
        params: list[SqlValue] = []

        if query.actor:
            escaped = query.actor.lower().translate(
                {ord("!"): "!!", ord("%"): "!%", ord("_"): "!_"}
            )
            where.append(f"{self._lower}(actor_name) LIKE ? ESCAPE '!'")
            params.append(f"%{escaped}%")

        for column, value in (("resource", query.resource), ("event", query.event)):
            if value is not None:
                where.append(f"{column} = ?")
                params.append(value)

        if query.since is not None:
            where.append("created_at >= ?")
            params.append(query.since)

        if query.until is not None:
            where.append("created_at < ?")
            params.append(query.until)

        return " AND ".join(where), params

    def _table(self) -> str:
        return self._db.table("panel_audit", PANEL_TABLES)


def _lower(value: object) -> str | None:
    return value.lower() if isinstance(value, str) else None


def _entry(row: dict[str, object]) -> AuditEntry:
    def text(name: str) -> str | None:
        value = row[name]

        return None if value is None else str(value)

    return AuditEntry(
        id=Database.int_of(row["id"]),
        actor=AuditActor(
            audit_values.actor_type(row["actor_type"]), text("actor_id"), str(row["actor_name"])
        ),
        event=str(row["event"]),
        resource=str(row["resource"]),
        target=text("target"),
        before=audit_values.decode(row["before_json"]),
        after=audit_values.decode(row["after_json"]),
        ip=text("ip"),
        user_agent=text("user_agent"),
        created_at=Database.int_of(row["created_at"]),
    )
