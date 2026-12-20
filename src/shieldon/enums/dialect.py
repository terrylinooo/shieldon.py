"""The SQL databases the SQL stores support, and the syntax that differs between them."""

from collections.abc import Sequence
from enum import StrEnum
from typing import Self


class Dialect(StrEnum):
    """The SQL databases the SQL stores support, and the syntax that differs between them.

    The values are PDO's driver names, as the PHP stores keep them.
    """

    MY_SQL = "mysql"
    POSTGRE_SQL = "pgsql"
    SQLITE = "sqlite"

    @classmethod
    def of(cls, connection: object) -> Self:
        """The dialect of a DB-API 2.0 connection, from the module of its driver.

        sqlite3 is SQLite; PyMySQL, mysqlclient (MySQLdb), MySQL Connector and
        MariaDB Connector are MySQL; psycopg, psycopg2 and pg8000 are
        PostgreSQL. Raises ValueError for any other driver.
        """
        driver = type(connection).__module__.split(".", 1)[0]
        dialect = _DRIVERS.get(driver)
        if dialect is None:
            msg = (
                f'The "{driver}" DB-API driver is not supported; use a MySQL, PostgreSQL '
                "or SQLite (sqlite3) connection."
            )
            raise ValueError(msg)
        return cls(dialect)

    def quote(self, identifier: str) -> str:
        """Quote an identifier.

        Callers pass only identifiers they validated, so this is about
        reserved words, not about escaping input.
        """
        return f"`{identifier}`" if self is Dialect.MY_SQL else f'"{identifier}"'

    def upsert(
        self, table: str, columns: Sequence[str], keys: Sequence[str], update: Sequence[str]
    ) -> str:
        """An upsert: insert ``columns``, or on a conflict on ``keys`` set ``update``.

        The updated columns take the values that were to be inserted.
        """
        placeholders = ", ".join("?" for _ in columns)
        # Identifiers only, which the caller validated; values are bound.
        sql = f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders})"  # noqa: S608

        if self is Dialect.MY_SQL:
            # VALUES(col) is deprecated since MySQL 8.0.20 but still works,
            # and MariaDB and MySQL 5.7 have no row alias (INSERT ... AS new).
            # Switch to the alias once those are no longer supported.
            return (
                sql
                + " ON DUPLICATE KEY UPDATE "
                + ", ".join(f"{column} = VALUES({column})" for column in update)
            )

        return (
            sql
            + f" ON CONFLICT ({', '.join(keys)}) DO UPDATE SET "
            + ", ".join(f"{column} = excluded.{column}" for column in update)
        )


_DRIVERS = {
    "sqlite3": "sqlite",
    "pymysql": "mysql",
    "MySQLdb": "mysql",
    "mysql": "mysql",
    "mariadb": "mysql",
    "psycopg": "pgsql",
    "psycopg2": "pgsql",
    "pg8000": "pgsql",
}
