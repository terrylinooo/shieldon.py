"""Creates and drops the tables of the admin panel's SQL stores."""

from typing import Final, final

from shieldon.enums.dialect import Dialect
from shieldon.storage.sql.database import Database

# The tables, without the Database's prefix. "panel_users", not "users":
# the PHP package's Laravel migration makes "shieldon_users", and a Python
# app and a PHP app may share one database.
PANEL_TABLES: Final = (
    "panel_users",
    "panel_sessions",
    "panel_limits",
    "panel_files",
    "panel_audit",
)

# An index: its name's suffix, its columns, whether it is unique.
type _Index = tuple[str, tuple[str, ...], bool]


@final
class PanelSchema:
    """Creates and drops the tables of the admin panel's SQL stores.

    ``panel_users`` holds the accounts (``SqlAccountStore``),
    ``panel_sessions`` the sessions (``SqlSessionStore``), ``panel_limits``
    the rate limits' counters (``SqlLimitStore``), ``panel_files`` the
    panel's own records by name, the two-factor policy
    (``SqlTwoFactorPolicyStore``) for now, and ``panel_audit`` the audit
    log (``SqlAuditLog``), with the
    ``Database``'s prefix: ``shieldon_panel_users`` by default. They are
    this port's own, and named apart from the PHP package's
    ``shieldon_users`` (a Laravel migration's), so in a database the two
    share neither reads nor writes the other's accounts.

    Every statement is idempotent, so ``create()`` can run on each deploy,
    beside ``SqlSchema(db).create()``. Times are Unix timestamps.
    """

    __slots__ = ("_db",)

    def __init__(self, db: Database) -> None:
        self._db = db

    def create(self) -> None:
        for sql in self.statements():
            self._db.run(sql)

    def drop(self) -> None:
        for table in reversed(PANEL_TABLES):
            self._db.run(f"DROP TABLE IF EXISTS {self._db.table(table, PANEL_TABLES)}")

    def statements(self) -> list[str]:
        dialect = self._db.dialect
        bigint = "INTEGER" if dialect is Dialect.SQLITE else "BIGINT"
        binary = ' COLLATE "C"' if dialect is Dialect.POSTGRE_SQL else ""
        ascii = " CHARACTER SET ascii COLLATE ascii_bin" if dialect is Dialect.MY_SQL else ""
        identity = {
            Dialect.MY_SQL: "id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY",
            Dialect.POSTGRE_SQL: "id BIGSERIAL PRIMARY KEY",
            Dialect.SQLITE: "id INTEGER PRIMARY KEY AUTOINCREMENT",
        }[dialect]

        return [
            *self._table(
                "panel_users",
                [
                    identity,
                    f"username VARCHAR(64){binary} NOT NULL",
                    "name VARCHAR(100) NOT NULL",
                    "password VARCHAR(255) NOT NULL",
                    "role VARCHAR(16) NOT NULL",
                    "permissions TEXT NOT NULL",
                    "two_factor_secret TEXT NULL",
                    f"two_factor_confirmed_at {bigint} NULL",
                    "two_factor_recovery_codes TEXT NULL",
                    f"two_factor_last_step {bigint} NULL",
                    f"last_login_at {bigint} NULL",
                    "last_login_ip VARCHAR(45) NULL",
                    f"created_at {bigint} NOT NULL",
                    f"updated_at {bigint} NOT NULL",
                ],
                [("_username_unique", ("username",), True), ("_role_index", ("role",), False)],
            ),
            *self._table(
                "panel_sessions",
                # The columns of the TypeScript and Go ports' table of the
                # same name, so a database the ports share holds one table
                # each can create; the sessions themselves are not shared.
                [
                    f"id CHAR(64){ascii} NOT NULL PRIMARY KEY",
                    f"account_id {bigint} NULL",
                    "data TEXT NOT NULL",
                    f"last_seen_at {bigint} NOT NULL",
                    f"expires_at {bigint} NOT NULL",
                ],
                [
                    ("_account_id_index", ("account_id",), False),
                    ("_expires_at_index", ("expires_at",), False),
                ],
            ),
            *self._table(
                "panel_limits",
                [
                    f"id CHAR(64){binary} NOT NULL PRIMARY KEY",
                    f"hits {bigint} NOT NULL",
                    f"reset_at {bigint} NOT NULL",
                ],
                [("_reset_at_index", ("reset_at",), False)],
            ),
            *self._table(
                "panel_files",
                [
                    f"name VARCHAR(64){binary} NOT NULL PRIMARY KEY",
                    "type VARCHAR(100) NOT NULL",
                    "content TEXT NOT NULL",
                    f"updated_at {bigint} NOT NULL",
                ],
                [],
            ),
            *self._table(
                "panel_audit",
                # The columns of the TypeScript and Go ports' table of the
                # same name, as panel_sessions: the details are JSON in
                # before_json and after_json, the event and the resource
                # compared byte for byte.
                [
                    identity,
                    "actor_type VARCHAR(16) NOT NULL",
                    "actor_id VARCHAR(64) NULL",
                    "actor_name VARCHAR(191) NOT NULL",
                    f"event VARCHAR(64){binary} NOT NULL",
                    f"resource VARCHAR(32){binary} NOT NULL",
                    "target VARCHAR(255) NULL",
                    "before_json TEXT NULL",
                    "after_json TEXT NULL",
                    "ip VARCHAR(45) NULL",
                    "user_agent VARCHAR(512) NULL",
                    f"created_at {bigint} NOT NULL",
                ],
                [
                    ("_created_at_index", ("created_at",), False),
                    ("_resource_index", ("resource",), False),
                    ("_event_index", ("event",), False),
                ],
            ),
        ]

    def _table(self, table: str, columns: list[str], indexes: list[_Index]) -> list[str]:
        name = self._db.table(table, PANEL_TABLES)
        quote = self._db.dialect.quote

        # MySQL has no CREATE INDEX IF NOT EXISTS, so its indexes go inline.
        if self._db.dialect is Dialect.MY_SQL:
            inline = [
                f"{'UNIQUE KEY' if unique else 'KEY'} "
                f"{quote(self._db.name(table, suffix, PANEL_TABLES))} ({', '.join(on)})"
                for suffix, on, unique in indexes
            ]
            body = ",\n    ".join([*columns, *inline])

            return [
                f"CREATE TABLE IF NOT EXISTS {name} (\n    {body}\n) "
                "ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin"
            ]

        body = ",\n    ".join(columns)

        return [
            f"CREATE TABLE IF NOT EXISTS {name} (\n    {body}\n)",
            *(
                f"CREATE {'UNIQUE ' if unique else ''}INDEX IF NOT EXISTS "
                f"{quote(self._db.name(table, suffix, PANEL_TABLES))} ON {name} ({', '.join(on)})"
                for suffix, on, unique in indexes
            ),
        ]
