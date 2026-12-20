"""The part of a DB-API 2.0 (PEP 249) connection the SQL stores use."""

from collections.abc import Sequence
from typing import Protocol

# What the SQL stores bind: text, integers and NULL.
type SqlValue = str | int | None
type SqlParams = tuple[SqlValue, ...] | dict[str, SqlValue]


class SqlCursor(Protocol):
    """The part of a PEP 249 cursor the SQL stores use."""

    @property
    def description(self) -> Sequence[Sequence[object]] | None: ...

    @property
    def rowcount(self) -> int: ...

    def execute(self, operation: str, parameters: SqlParams, /) -> object: ...

    def fetchall(self) -> Sequence[Sequence[object]]: ...

    def close(self) -> None: ...


class SqlConnection(Protocol):
    """The part of a PEP 249 connection the SQL stores use (PHP: PDO).

    ``sqlite3.Connection`` is one; so are the connections of PyMySQL,
    mysqlclient, psycopg, psycopg2 and pg8000. The connection must not be in
    autocommit mode: ``Database`` commits each statement, or each group of
    statements it runs atomically, itself.
    """

    def cursor(self) -> SqlCursor: ...

    def commit(self) -> None: ...

    def rollback(self) -> None: ...
