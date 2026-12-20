"""Connections for the SQL contract tests (PHP: tests/Core/Fakes/TestDatabases.php).

SQLite in memory always, through the sqlite3 module of the standard library.
MySQL and PostgreSQL when ``SHIELDON_TEST_{MYSQL,PGSQL}_DSN`` is set and one
of their drivers is installed: PyMySQL, mysqlclient or MySQL Connector for
MySQL, psycopg or psycopg2 for PostgreSQL. The DSN is a URL
(``mysql://user:password@host:3306/shieldon``,
``postgresql://user:password@host:5432/shieldon``);
``SHIELDON_TEST_{MYSQL,PGSQL}_{USER,PASSWORD}`` override the URL's user and
password, as in PHP. Their drivers are not in the standard library, so by
default only SQLite runs, and the SQL that differs for the other two is
also checked on a ScriptedConnection (see PORTING.md).

Each connection gets fresh tables under a random prefix, as in PHP, so
parallel runs can share one database server.
"""

import importlib
import importlib.util
import os
import secrets
import sqlite3
from typing import Final, cast
from urllib.parse import unquote, urlsplit

from shieldon.contracts.sql_connection import SqlConnection
from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_schema import SqlSchema

DIALECTS: Final = ("sqlite", "mysql", "pgsql")

_DRIVERS: Final = {
    "mysql": ("pymysql", "MySQLdb", "mysql.connector"),
    "pgsql": ("psycopg", "psycopg2"),
}


def connect(path: str = ":memory:") -> sqlite3.Connection:
    """A sqlite3 connection the threads of a test may share."""
    return sqlite3.connect(path, check_same_thread=False)


def open_connection(dialect: str) -> SqlConnection | None:
    """A connection to ``dialect``, or None when it is not configured or has no driver."""
    if dialect == "sqlite":
        return connect()

    env = f"SHIELDON_TEST_{dialect.upper()}"
    dsn = os.environ.get(f"{env}_DSN", "")
    if dsn == "":
        return None

    url = urlsplit(dsn)
    user = os.environ.get(f"{env}_USER") or unquote(url.username or "")
    password = os.environ.get(f"{env}_PASSWORD") or unquote(url.password or "")

    for name in _DRIVERS[dialect]:
        try:
            driver = importlib.import_module(name)
        except ImportError:
            continue

        if dialect == "pgsql":
            options = {"user": user, "password": password} if user else {}
            return cast(SqlConnection, driver.connect(dsn, **options))

        return cast(
            SqlConnection,
            driver.connect(
                host=url.hostname or "127.0.0.1",
                port=url.port or 3306,
                user=user,
                password=password,
                database=unquote(url.path.lstrip("/")),
                charset="utf8mb4",
            ),
        )

    return None


def configured() -> tuple[str, ...]:
    """The dialects there is a connection for: SQLite, and the others a DSN and a driver allow.

    The tests are made only for these, so an unconfigured dialect adds no
    skipped test to every run.
    """
    return tuple(
        dialect
        for dialect in DIALECTS
        if dialect == "sqlite"
        or (
            os.environ.get(f"SHIELDON_TEST_{dialect.upper()}_DSN", "") != ""
            and any(_installed(name) for name in _DRIVERS[dialect])
        )
    )


def _installed(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except ImportError:  # The parent package of a submodule is missing.
        return False


def create(connection: SqlConnection, prefix: str | None = None) -> Database:
    """A Database on ``connection`` with freshly created tables."""
    db = Database(connection, prefix if prefix is not None else random_prefix())
    SqlSchema(db).create()

    return db


def random_prefix() -> str:
    return "t" + secrets.token_hex(4) + "_"
