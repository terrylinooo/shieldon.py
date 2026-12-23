"""A DB-API 2.0 connection with the table prefix the SQL stores share."""

import contextlib
import re
import sqlite3
import sys
import threading
from collections.abc import Callable, Collection, Sequence
from decimal import Decimal
from typing import Final, final

from shieldon.contracts.sql_connection import SqlConnection, SqlParams, SqlValue
from shieldon.enums.dialect import Dialect

_PREFIX: Final = re.compile(r"(?:[A-Za-z_][A-Za-z0-9_]{0,31})?")
_PARAMSTYLES: Final = frozenset({"qmark", "format", "pyformat", "numeric", "named"})


@final
class Database:
    """A DB-API 2.0 connection with the table prefix the SQL stores share (PHP: PDO).

    Table names are a fixed set joined to a validated prefix, and every
    value goes through a bound parameter, so nothing from a request ever
    becomes SQL. The SQL is written with "?" placeholders, as for PDO, and
    turned into the driver's ``paramstyle``.

    The connection must not be in autocommit mode: like PDO outside a
    transaction, every statement is committed as it runs, and
    ``atomically()`` runs a group of them in one transaction. A statement
    that fails, or fails to commit, outside ``atomically()`` is rolled back,
    so a failed write never leaves the connection in a transaction that
    holds locks or, on PostgreSQL, refuses every later statement. Leave the
    transactions of the connection to this class (open your own with
    ``atomically()``); give the stores a connection of their own. Every
    statement holds a lock, so the threads of one process may share it when
    the driver allows (``sqlite3.connect(check_same_thread=False)``).

    On ``sqlite3.connect(path)`` the SQL stores are the file-backed stores
    (there is no separate file store, as in PHP).

    The tests run the store contracts on Python's ``sqlite3``, and on MySQL
    and PostgreSQL (PyMySQL, MySQL Connector, psycopg, psycopg2) when given a
    server. The SQL is PHP's, which PHP tests on MySQL 8.0 and PostgreSQL 17;
    it is meant to run on MySQL 5.7+, MariaDB 10.3+, PostgreSQL 10+ and
    SQLite 3.24+ (the first versions with the upserts it uses).
    """

    __slots__ = ("_connection", "_depth", "_dialect", "_lock", "_paramstyle", "_prefix")

    # The tables of the SQL stores, created by SqlSchema.
    TABLES: Final = (
        "rules",
        "logs",
        "settings",
        "counters",
        "pool_members",
        "edge_syncs",
        "edge_entries",
        "components",
    )

    def __init__(
        self,
        connection: SqlConnection,
        prefix: str = "shieldon_",
        dialect: Dialect | None = None,
        paramstyle: str | None = None,
    ) -> None:
        """Raise ValueError for a prefix that is not an identifier or a connection it cannot use.

        ``dialect`` defaults to the one of the connection's driver
        (``Dialect.of()``), ``paramstyle`` to the driver module's.
        """
        self.check_prefix(prefix)

        if _autocommits(connection):
            msg = "The connection must not be in autocommit mode; Database commits itself."
            raise ValueError(msg)

        style = paramstyle if paramstyle is not None else _driver_paramstyle(connection)
        if style not in _PARAMSTYLES:
            msg = f'"{style}" is not a DB-API paramstyle.'
            raise ValueError(msg)

        self._connection = connection
        self._prefix = prefix
        self._dialect = dialect if dialect is not None else Dialect.of(connection)
        self._paramstyle = style
        self._depth = 0
        self._lock = threading.RLock()

    @staticmethod
    def check_prefix(prefix: str) -> None:
        """Raise ValueError unless ``prefix`` is empty or an identifier of up to 32 characters."""
        if _PREFIX.fullmatch(prefix) is None:
            msg = (
                "The table prefix must be empty or up to 32 letters, digits and underscores "
                f'not starting with a digit, "{prefix}" given.'
            )
            raise ValueError(msg)

    @property
    def connection(self) -> SqlConnection:
        return self._connection

    @property
    def prefix(self) -> str:
        return self._prefix

    @property
    def dialect(self) -> Dialect:
        return self._dialect

    def table(self, name: str, among: Collection[str] = TABLES) -> str:
        """The quoted, prefixed name of one of ``among``; ValueError for another.

        ``among`` is TABLES unless a caller keeps tables of its own; it is
        a fixed set too, never a name from a request.
        """
        return self._dialect.quote(self.name(name, among=among))

    def name(self, table: str, suffix: str = "", among: Collection[str] = TABLES) -> str:
        """The prefixed name of one of ``among`` (TABLES), or of an index on one, unquoted.

        Raises ValueError when ``table`` is not one of them.
        """
        if table not in among:
            msg = f'"{table}" is not a Shieldon table.'
            raise ValueError(msg)

        return self._prefix + table + suffix

    def run(self, sql: str, params: Sequence[SqlValue | bool] = ()) -> int:
        """Run a statement; return how many rows it changed (the driver's rowcount)."""
        return self._execute(sql, params, fetch=False)[0]

    def rows(self, sql: str, params: Sequence[SqlValue | bool] = ()) -> list[dict[str, object]]:
        """The rows of a query, each by column name (PDO's FETCH_ASSOC)."""
        return self._execute(sql, params, fetch=True)[1]

    def column(self, sql: str, params: Sequence[SqlValue | bool] = ()) -> list[object]:
        """The first column of every row (PDO's FETCH_COLUMN)."""
        return [next(iter(row.values())) for row in self.rows(sql, params)]

    def value(self, sql: str, params: Sequence[SqlValue | bool] = ()) -> object:
        """The first column of the first row, or None when there is no row."""
        values = self.column(sql, params)

        return values[0] if values else None

    def atomically[T](self, callback: Callable[[], T]) -> T:
        """Run ``callback`` in a transaction, or in the enclosing ``atomically()``'s.

        The transaction is committed when ``callback`` returns and rolled
        back when it raises. It is opened before ``callback`` runs, as PDO's
        ``beginTransaction()`` does, so the reads that come before the first
        write are in it too.
        """
        with self._lock:
            if self._depth > 0:
                return callback()

            self._depth += 1
            try:
                self._begin()
                result = callback()
                self._connection.commit()
            except BaseException:
                self._connection.rollback()
                raise
            finally:
                self._depth -= 1

            return result

    @staticmethod
    def int_of(value: object) -> int:
        """PHP's ``(int)`` of a value a driver returned: 0 for anything not a number."""
        try:
            if isinstance(value, int | float | Decimal):
                return int(value)

            if isinstance(value, str | bytes):
                return int(Decimal(value.decode() if isinstance(value, bytes) else value))
        except (ArithmeticError, ValueError):
            return 0

        return 0

    def _execute(
        self, sql: str, params: Sequence[SqlValue | bool], fetch: bool
    ) -> tuple[int, list[dict[str, object]]]:
        # Bind booleans as integers: every dialect compares them as 1 and 0.
        bound = tuple(int(value) if isinstance(value, bool) else value for value in params)

        with self._lock:
            try:
                cursor = self._connection.cursor()
                try:
                    cursor.execute(*_bind(sql, bound, self._paramstyle))
                    rows: list[dict[str, object]] = []
                    if fetch:
                        names = [str(column[0]) for column in cursor.description or ()]
                        rows = [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]
                    count = cursor.rowcount
                finally:
                    cursor.close()

                if self._depth == 0:
                    self._connection.commit()
            except BaseException:
                # PDO outside a transaction autocommits, so a statement that
                # fails, or fails to commit, leaves nothing behind; end the
                # transaction the driver opened for it.
                if self._depth == 0:
                    self._rollback_quietly()
                raise

            return count, rows

    def _begin(self) -> None:
        """Open the transaction of the outermost ``atomically()``.

        DB-API drivers open one implicitly before the first statement, but
        sqlite3's legacy transaction control does so only before a write,
        which would leave the reads before it outside the transaction.
        """
        connection = self._connection
        if isinstance(connection, sqlite3.Connection) and not connection.in_transaction:
            level = connection.isolation_level
            connection.execute(f"BEGIN {level}" if level else "BEGIN")

    def _rollback_quietly(self) -> None:
        """Roll back, keeping the error that made it necessary over any of the rollback's own."""
        # The statement's error is the one to raise.
        with contextlib.suppress(Exception):
            self._connection.rollback()


def _bind(sql: str, params: tuple[SqlValue, ...], paramstyle: str) -> tuple[str, SqlParams]:
    """``sql`` written with "?" placeholders, and ``params``, in the driver's paramstyle."""
    if paramstyle == "qmark":
        return sql, params

    # format and pyformat drivers read "%" as the start of a placeholder.
    escape = paramstyle in {"format", "pyformat"}
    parts: list[str] = []
    count = 0
    quote: str | None = None

    for char in sql:
        if quote is not None:
            if char == quote:
                quote = None
        elif char in "'\"`":
            quote = char
        elif char == "?":
            count += 1
            parts.append(
                "%s" if escape else f":{count}" if paramstyle == "numeric" else f":p{count}"
            )
            continue

        parts.append("%%" if escape and char == "%" else char)

    translated = "".join(parts)

    if paramstyle == "named":
        return translated, {f"p{index}": value for index, value in enumerate(params, start=1)}

    return translated, params


def _autocommits(connection: object) -> bool:
    """Whether the connection commits each statement itself, so a rollback would undo nothing."""
    if isinstance(connection, sqlite3.Connection):
        # autocommit=True, or the legacy autocommit mode (isolation_level=None).
        return connection.autocommit is True or connection.isolation_level is None

    autocommit = getattr(connection, "autocommit", None)
    if callable(autocommit):
        # mysqlclient (MySQLdb): autocommit(on) is a setter; get_autocommit() reads it.
        getter = getattr(connection, "get_autocommit", None)
        autocommit = getter() if callable(getter) else None

    return autocommit is True or getattr(connection, "autocommit_mode", None) is True


def _driver_paramstyle(connection: object) -> str:
    """The ``paramstyle`` of the driver: of the most specific module of its class that has one.

    MySQL Connector's connections live in ``mysql.connector.connection``,
    and ``paramstyle`` in ``mysql.connector``, not in the ``mysql`` package.
    """
    parts = type(connection).__module__.split(".")

    for end in range(len(parts), 0, -1):
        style = getattr(sys.modules.get(".".join(parts[:end])), "paramstyle", None)
        if isinstance(style, str):
            return style

    return "qmark"
