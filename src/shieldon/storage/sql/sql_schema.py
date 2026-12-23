"""Creates and drops the tables of the SQL stores."""

from typing import final

from shieldon.enums.dialect import Dialect
from shieldon.storage.sql.database import Database

# An index: its name's suffix, its columns, whether it is unique.
type _Index = tuple[str, tuple[str, ...], bool]
type _Table = tuple[list[str], list[_Index]]


@final
class SqlSchema:
    """Creates and drops the tables of the SQL stores (PHP: PdoSchema).

    Every statement is idempotent, so ``create()`` can run on each deploy.

    Times are Unix timestamps in BIGINT columns, so no database time zone is
    involved. Text that is compared or sorted (IP addresses, keys) uses a
    binary collation, so every database orders it the same way. The tables,
    columns and indexes are PHP's, so a Python and a PHP site can share them.
    """

    __slots__ = ("_db",)

    def __init__(self, db: Database) -> None:
        self._db = db

    def create(self) -> None:
        """Create the tables and their indexes that do not exist yet.

        Run it again after an upgrade to add the indexes a new version brings
        to a table there is.
        """
        for sql in self.statements():
            self._db.run(sql)

        if self._db.dialect is Dialect.MY_SQL:
            self._add_missing_my_sql_indexes()

    def drop(self) -> None:
        for table in reversed(Database.TABLES):
            self._db.run(f"DROP TABLE IF EXISTS {self._db.table(table)}")

    def statements(self) -> list[str]:
        statements: list[str] = []

        for table, (columns, indexes) in self._tables().items():
            statements += self._create_table(table, columns, indexes)

        return statements

    def _tables(self) -> dict[str, _Table]:
        """Columns and indexes of each table."""
        dialect = self._db.dialect
        bigint = "INTEGER" if dialect is Dialect.SQLITE else "BIGINT"
        binary = self._binary()

        def key(length: int) -> str:
            return f"VARCHAR({length}){binary}"

        identity = {
            Dialect.MY_SQL: "id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY",
            Dialect.POSTGRE_SQL: "id BIGSERIAL PRIMARY KEY",
            Dialect.SQLITE: "id INTEGER PRIMARY KEY AUTOINCREMENT",
        }[dialect]

        return {
            "rules": (
                [
                    f"ip {key(45)} NOT NULL PRIMARY KEY",
                    "type VARCHAR(16) NOT NULL",
                    "reason VARCHAR(32) NOT NULL",
                    f"created_at {bigint} NOT NULL",
                    f"expires_at {bigint} NULL",
                    "attempts INTEGER NOT NULL DEFAULT 0",
                    f"last_attempt_at {bigint} NULL",
                ],
                [
                    ("_type_created_at_index", ("type", "created_at"), False),
                    # RuleRepository.edge_bans(): the manual bans, and the bans for good.
                    ("_type_reason_created_at_index", ("type", "reason", "created_at"), False),
                    (
                        "_type_expires_at_created_at_index",
                        ("type", "expires_at", "created_at"),
                        False,
                    ),
                    ("_created_at_index", ("created_at",), False),
                    ("_expires_at_index", ("expires_at",), False),
                ],
            ),
            "logs": (
                [
                    identity,
                    f"ip {key(45)} NOT NULL",
                    "action VARCHAR(16) NOT NULL",
                    "reason VARCHAR(32) NULL",
                    "detail VARCHAR(255) NULL",
                    "method VARCHAR(16) NOT NULL",
                    "path VARCHAR(2048) NOT NULL",
                    "user_agent VARCHAR(512) NOT NULL",
                    f"occurred_at {bigint} NOT NULL",
                ],
                [
                    ("_occurred_at_index", ("occurred_at",), False),
                    ("_ip_occurred_at_index", ("ip", "occurred_at"), False),
                ],
            ),
            "settings": (
                [f"name {key(191)} NOT NULL PRIMARY KEY", "value TEXT NOT NULL"],
                [],
            ),
            "counters": (
                [
                    f"name {key(191)} NOT NULL PRIMARY KEY",
                    f"value {bigint} NOT NULL",
                    f"expires_at {bigint} NOT NULL",
                ],
                [("_expires_at_index", ("expires_at",), False)],
            ),
            "pool_members": (
                [
                    identity,
                    f"pool {key(191)} NOT NULL",
                    f"member CHAR(64){self._ascii()} NOT NULL",
                    f"seen_at {bigint} NOT NULL",
                    f"expires_at {bigint} NOT NULL",
                ],
                [
                    ("_pool_member_unique", ("pool", "member"), True),
                    ("_pool_seen_at_index", ("pool", "seen_at"), False),
                    ("_expires_at_index", ("expires_at",), False),
                ],
            ),
            "edge_syncs": (
                [
                    f"name {key(64)} NOT NULL PRIMARY KEY",
                    "provider VARCHAR(64) NOT NULL",
                    f"synced_at {bigint} NOT NULL",
                    "added INTEGER NOT NULL DEFAULT 0",
                    "removed INTEGER NOT NULL DEFAULT 0",
                    "unchanged INTEGER NOT NULL DEFAULT 0",
                    "duplicates INTEGER NOT NULL DEFAULT 0",
                    "over_cap INTEGER NOT NULL DEFAULT 0",
                    "held INTEGER NULL",
                    "excluded TEXT NOT NULL",
                    "error TEXT NULL",
                ],
                [],
            ),
            "edge_entries": (
                [identity, f"name {key(64)} NOT NULL", f"cidr {key(49)} NOT NULL"],
                [
                    ("_name_cidr_unique", ("name", "cidr"), True),
                    ("_cidr_index", ("cidr",), False),
                ],
            ),
            # The components built in the panel (PHP: the Laravel package's
            # shieldon_components); MATCH is a reserved word in MySQL.
            "components": (
                [
                    identity,
                    "name VARCHAR(100) NOT NULL",
                    "description VARCHAR(500) NOT NULL DEFAULT ''",
                    f"{dialect.quote('match')} VARCHAR(8) NOT NULL",
                    "action VARCHAR(16) NOT NULL",
                    "conditions TEXT NOT NULL",
                    f"created_at {bigint} NOT NULL",
                    f"updated_at {bigint} NOT NULL",
                ],
                [],
            ),
        }

    def _add_missing_my_sql_indexes(self) -> None:
        """Add the indexes a MySQL table there is lacks.

        MySQL has no CREATE INDEX IF NOT EXISTS, and its indexes go inline in
        CREATE TABLE IF NOT EXISTS, which skips a table there is.
        """
        for table, (_, indexes) in self._tables().items():
            for suffix, on, unique in indexes:
                index = self._db.name(table, suffix)
                exists = self._db.value(
                    "SELECT COUNT(*) FROM information_schema.statistics "
                    "WHERE table_schema = DATABASE() AND table_name = ? AND index_name = ?",
                    (self._db.name(table), index),
                )

                if Database.int_of(exists) == 0:
                    self._db.run(
                        f"CREATE {'UNIQUE ' if unique else ''}INDEX "
                        f"{self._db.dialect.quote(index)} ON {self._db.table(table)} "
                        f"({', '.join(on)})"
                    )

    def _create_table(self, table: str, columns: list[str], indexes: list[_Index]) -> list[str]:
        name = self._db.table(table)
        quote = self._db.dialect.quote

        # MySQL has no CREATE INDEX IF NOT EXISTS, so its indexes go inline.
        if self._db.dialect is Dialect.MY_SQL:
            inline = [
                f"{'UNIQUE KEY' if unique else 'KEY'} "
                f"{quote(self._db.name(table, suffix))} ({', '.join(on)})"
                for suffix, on, unique in indexes
            ]
            body = ",\n    ".join([*columns, *inline])

            return [
                f"CREATE TABLE IF NOT EXISTS {name} (\n    {body}\n) "
                "ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin"
            ]

        body = ",\n    ".join(columns)
        statements = [f"CREATE TABLE IF NOT EXISTS {name} (\n    {body}\n)"]

        statements += [
            f"CREATE {'UNIQUE ' if unique else ''}INDEX IF NOT EXISTS "
            f"{quote(self._db.name(table, suffix))} ON {name} ({', '.join(on)})"
            for suffix, on, unique in indexes
        ]

        return statements

    def _ascii(self) -> str:
        """Pool members are hex SHA-256 hashes; on MySQL, an ASCII column keeps their index small.

        utf8mb4 would reserve four bytes per character; ASCII keeps the
        unique index on (pool, member) small and within the index length
        limit of older row formats.
        """
        return (
            " CHARACTER SET ascii COLLATE ascii_bin" if self._db.dialect is Dialect.MY_SQL else ""
        )

    def _binary(self) -> str:
        """A collation that compares and sorts bytes.

        MySQL tables get one as their default; SQLite compares bytes already.
        """
        return ' COLLATE "C"' if self._db.dialect is Dialect.POSTGRE_SQL else ""
