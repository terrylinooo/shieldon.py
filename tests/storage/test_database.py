"""DatabaseTest.php: the connection wrapper and the schema of the SQL stores."""

import sqlite3
import sys
import types
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Literal

import pytest
from tests.fakes.databases import connect, create
from tests.fakes.scripted_connection import ScriptedConnection, ScriptedCursor

from shieldon.contracts.sql_connection import SqlParams
from shieldon.enums.dialect import Dialect
from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_schema import SqlSchema


@pytest.fixture
def connection() -> Iterator[sqlite3.Connection]:
    with connect() as opened:
        yield opened
    opened.close()


@pytest.mark.parametrize("prefix", ["", "shieldon_", "App_2", "_x"])
def test_accepts_an_empty_or_identifier_prefix(connection: sqlite3.Connection, prefix: str) -> None:
    assert Database(connection, prefix).table("rules") == f'"{prefix}rules"'


@pytest.mark.parametrize(
    "prefix", ["1x", "shieldon_\n", "a-b", "a b", 'x"; DROP TABLE users; --', "p" * 33]
)
def test_rejects_a_prefix_that_is_not_an_identifier(
    connection: sqlite3.Connection, prefix: str
) -> None:
    with pytest.raises(ValueError, match="The table prefix must be empty or up to 32"):
        Database(connection, prefix)


def test_rejects_an_unsupported_driver() -> None:
    with pytest.raises(ValueError, match=r'^The "tests" DB-API driver is not supported'):
        Database(ScriptedConnection())


def test_rejects_a_table_that_is_not_one_of_its_own(connection: sqlite3.Connection) -> None:
    with pytest.raises(ValueError, match=r'^"accounts" is not a Shieldon table\.$'):
        Database(connection).table("accounts")


def test_names_the_tables_a_caller_keeps_too(connection: sqlite3.Connection) -> None:
    own = ("panel_users",)

    assert Database(connection).table("panel_users", among=own) == '"shieldon_panel_users"'
    assert (
        Database(connection, "app_").name("panel_users", "_index", own) == "app_panel_users_index"
    )

    with pytest.raises(ValueError, match=r'^"rules" is not a Shieldon table\.$'):
        Database(connection).table("rules", among=own)


# PHP: "requires a connection that throws on errors" (PDO::ERRMODE_EXCEPTION).
# DB-API drivers always raise; what Database needs instead is a connection
# that leaves the commits to it.
def test_requires_a_connection_that_is_not_in_autocommit_mode() -> None:
    legacy = sqlite3.connect(":memory:", isolation_level=None)
    modern = sqlite3.connect(":memory:", autocommit=True)
    other = ScriptedConnection()
    other.autocommit = True  # type: ignore[attr-defined]

    try:
        for connection in (legacy, modern, other):
            with pytest.raises(ValueError, match="must not be in autocommit mode"):
                Database(connection, dialect=Dialect.SQLITE)
    finally:
        legacy.close()
        modern.close()


def test_quotes_identifiers_per_dialect() -> None:
    assert Dialect.MY_SQL.quote("t") == "`t`"
    assert Dialect.POSTGRE_SQL.quote("t") == '"t"'
    assert Dialect.SQLITE.quote("t") == '"t"'


def test_builds_an_upsert_per_dialect() -> None:
    assert (
        Dialect.MY_SQL.upsert("`t`", ["a", "b"], ["a"], ["b"])
        == "INSERT INTO `t` (a, b) VALUES (?, ?) ON DUPLICATE KEY UPDATE b = VALUES(b)"
    )
    assert (
        Dialect.POSTGRE_SQL.upsert('"t"', ["a", "b"], ["a"], ["b"])
        == 'INSERT INTO "t" (a, b) VALUES (?, ?) ON CONFLICT (a) DO UPDATE SET b = excluded.b'
    )


def test_runs_a_callback_in_a_transaction_and_rolls_it_back_on_failure(
    connection: sqlite3.Connection,
) -> None:
    db = create(connection)

    def fail() -> None:
        db.run(f"INSERT INTO {db.table('settings')} (name, value) VALUES ('a', '1')")
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        db.atomically(fail)

    assert db.value(f"SELECT COUNT(*) FROM {db.table('settings')}") == 0
    assert db.atomically(lambda: "done") == "done"
    assert not connection.in_transaction


# PHP opens the outer transaction on the PDO itself; in Python the caller
# opens it with atomically(), so the stores' own atomically() joins it.
def test_joins_a_transaction_the_caller_already_opened(connection: sqlite3.Connection) -> None:
    db = create(connection)
    table = db.table("settings")

    def outer() -> None:
        db.atomically(lambda: db.run(f"INSERT INTO {table} (name, value) VALUES ('a', '1')"))
        db.run(f"INSERT INTO {table} (name, value) VALUES ('b', '1')")

        assert connection.in_transaction

        raise RuntimeError("roll back both")

    with pytest.raises(RuntimeError, match="roll back both"):
        db.atomically(outer)

    assert db.value(f"SELECT COUNT(*) FROM {table}") == 0


@pytest.mark.parametrize("dialect", list(Dialect), ids=lambda dialect: dialect.value)
def test_creates_prefixed_tables_and_indexes_for_every_dialect(
    connection: sqlite3.Connection, dialect: Dialect
) -> None:
    # A connection named as another dialect; statements() only builds SQL.
    sql = "\n".join(SqlSchema(Database(connection, "app_", dialect=dialect)).statements())

    for name in (
        "app_rules",
        "app_logs",
        "app_settings",
        "app_counters",
        "app_pool_members",
        "app_pool_members_pool_member_unique",
    ):
        assert name in sql
    assert "shieldon_" not in sql

    # Hex hashes need one byte per character, not the four utf8mb4 reserves.
    if dialect is Dialect.MY_SQL:
        assert "member CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL" in sql
    else:
        assert "member CHAR(64) NOT NULL" in sql
        assert "ascii" not in sql


# -- Python only -------------------------------------------------------------


def test_commits_each_statement_run_outside_a_transaction(tmp_path: Path) -> None:
    path = str(tmp_path / "shared.db")
    writer, reader = connect(path), connect(path)

    try:
        db = create(writer)
        db.run(f"INSERT INTO {db.table('settings')} (name, value) VALUES (?, ?)", ("a", "1"))

        assert reader.execute(f"SELECT name FROM {db.table('settings')}").fetchall() == [("a",)]
    finally:
        writer.close()
        reader.close()


def test_reads_rows_columns_and_values(connection: sqlite3.Connection) -> None:
    db = create(connection)
    table = db.table("settings")
    db.run(f"INSERT INTO {table} (name, value) VALUES (?, ?), (?, ?)", ("a", "1", "b", "2"))

    assert db.rows(f"SELECT name, value FROM {table} ORDER BY name") == [
        {"name": "a", "value": "1"},
        {"name": "b", "value": "2"},
    ]
    assert db.column(f"SELECT name FROM {table} ORDER BY name DESC") == ["b", "a"]
    assert db.value(f"SELECT value FROM {table} WHERE name = ?", ("b",)) == "2"
    assert db.value(f"SELECT value FROM {table} WHERE name = ?", ("missing",)) is None
    assert db.run(f"DELETE FROM {table} WHERE name IN (?, ?)", ("a", "b")) == 2


def test_binds_booleans_as_integers() -> None:
    connection = ScriptedConnection()
    Database(connection, dialect=Dialect.SQLITE).run("SELECT ?, ?", (True, False))

    assert connection.executed == [("SELECT ?, ?", (1, 0))]


def test_exposes_its_connection_prefix_and_dialect(connection: sqlite3.Connection) -> None:
    db = Database(connection, "app_")

    assert db.connection is connection
    assert db.prefix == "app_"
    assert db.dialect is Dialect.SQLITE
    assert db.name("rules", "_index") == "app_rules_index"


@pytest.mark.parametrize(
    ("paramstyle", "sql", "params"),
    [
        ("qmark", "SELECT ? WHERE a LIKE '%?' AND b = ?", ("x", 2)),
        ("format", "SELECT %s WHERE a LIKE '%%?' AND b = %s", ("x", 2)),
        ("pyformat", "SELECT %s WHERE a LIKE '%%?' AND b = %s", ("x", 2)),
        ("numeric", "SELECT :1 WHERE a LIKE '%?' AND b = :2", ("x", 2)),
        ("named", "SELECT :p1 WHERE a LIKE '%?' AND b = :p2", {"p1": "x", "p2": 2}),
    ],
)
def test_writes_placeholders_in_the_paramstyle_of_the_driver(
    paramstyle: str, sql: str, params: SqlParams
) -> None:
    connection = ScriptedConnection()
    db = Database(connection, dialect=Dialect.POSTGRE_SQL, paramstyle=paramstyle)

    db.run("SELECT ? WHERE a LIKE '%?' AND b = ?", ("x", 2))

    assert connection.executed == [(sql, params)]


def test_leaves_question_marks_in_quoted_names_alone() -> None:
    connection = ScriptedConnection()
    db = Database(connection, dialect=Dialect.MY_SQL, paramstyle="format")

    db.run('SELECT `a?`, "b?" FROM t WHERE c = ?', ("x",))

    assert connection.executed == [('SELECT `a?`, "b?" FROM t WHERE c = %s', ("x",))]


def test_takes_the_paramstyle_of_the_driver_module(monkeypatch: pytest.MonkeyPatch) -> None:
    driver = types.ModuleType("fakedriver")
    driver.paramstyle = "pyformat"  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "fakedriver", driver)

    class DriverConnection:
        def __init__(self) -> None:
            self.scripted = ScriptedConnection()

        def cursor(self) -> ScriptedCursor:
            return self.scripted.cursor()

        def commit(self) -> None:
            self.scripted.commit()

        def rollback(self) -> None:
            self.scripted.rollback()

    DriverConnection.__module__ = "fakedriver.connections"
    connection = DriverConnection()

    Database(connection, dialect=Dialect.POSTGRE_SQL).run("SELECT ?", ("x",))
    driver.paramstyle = None  # type: ignore[attr-defined]
    Database(connection, dialect=Dialect.POSTGRE_SQL).run("SELECT ?", ("x",))

    assert connection.scripted.executed == [("SELECT %s", ("x",)), ("SELECT ?", ("x",))]


def test_refuses_an_unknown_paramstyle(connection: sqlite3.Connection) -> None:
    with pytest.raises(ValueError, match=r'^"dollar" is not a DB-API paramstyle\.$'):
        Database(connection, paramstyle="dollar")


def test_closes_its_cursors_and_rolls_back_a_failed_transaction() -> None:
    connection = ScriptedConnection()
    db = Database(connection, dialect=Dialect.SQLITE)

    def fail() -> None:
        db.run("UPDATE t SET a = 1")
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        db.atomically(fail)

    assert (connection.commits, connection.rollbacks, connection.closed_cursors) == (0, 1, 1)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (7, 7),
        (True, 1),
        (2.9, 2),
        (Decimal("12"), 12),
        ("42", 42),
        (b"5", 5),
        (" 1e3 ", 1000),
        ("abc", 0),
        (float("nan"), 0),
        (Decimal("Infinity"), 0),
        (b"\xff", 0),
        (None, 0),
        ([1], 0),
    ],
)
def test_reads_a_number_a_driver_returned_as_php_casts_it(value: object, expected: int) -> None:
    assert Database.int_of(value) == expected


# -- A statement that fails outside atomically() -----------------------------


def test_rolls_back_a_statement_that_fails_outside_a_transaction() -> None:
    def refuse(sql: str, params: SqlParams) -> int:
        raise sqlite3.IntegrityError("duplicate key")

    connection = ScriptedConnection(refuse)
    db = Database(connection, dialect=Dialect.POSTGRE_SQL)

    with pytest.raises(sqlite3.IntegrityError, match="duplicate key"):
        db.run("INSERT INTO t (a) VALUES (?)", (1,))

    assert (connection.commits, connection.rollbacks, connection.closed_cursors) == (0, 1, 1)


def test_keeps_the_error_of_the_statement_when_the_rollback_fails_too() -> None:
    def refuse(sql: str, params: SqlParams) -> int:
        raise sqlite3.OperationalError("connection lost")

    class Unreachable(ScriptedConnection):
        def rollback(self) -> None:
            super().rollback()
            raise sqlite3.InterfaceError("cannot roll back")

    connection = Unreachable(refuse)

    with pytest.raises(sqlite3.OperationalError, match="connection lost"):
        Database(connection, dialect=Dialect.MY_SQL).rows("SELECT 1")

    assert connection.rollbacks == 1


def test_rolls_back_a_statement_that_fails_to_commit_outside_a_transaction() -> None:
    class Busy(ScriptedConnection):
        def commit(self) -> None:
            raise sqlite3.OperationalError("database is locked")

    connection = Busy()

    with pytest.raises(sqlite3.OperationalError, match="locked"):
        Database(connection, dialect=Dialect.SQLITE).run("UPDATE t SET a = 1")

    assert connection.rollbacks == 1


def test_leaves_the_rollback_of_a_failed_statement_in_a_transaction_to_atomically() -> None:
    def refuse(sql: str, params: SqlParams) -> int:
        raise sqlite3.IntegrityError("duplicate key")

    connection = ScriptedConnection(refuse)
    db = Database(connection, dialect=Dialect.POSTGRE_SQL)

    with pytest.raises(sqlite3.IntegrityError):
        db.atomically(lambda: db.run("INSERT INTO t (a) VALUES (1)"))

    assert (connection.commits, connection.rollbacks) == (0, 1)


def test_a_failed_write_does_not_keep_other_connections_from_writing(tmp_path: Path) -> None:
    path = str(tmp_path / "shared.db")
    first = sqlite3.connect(path, check_same_thread=False, timeout=0)
    second = sqlite3.connect(path, check_same_thread=False, timeout=0)

    try:
        one = create(first)
        two = Database(second, one.prefix)
        table = one.table("settings")
        one.run(f"INSERT INTO {table} (name, value) VALUES ('a', '1')")

        with pytest.raises(sqlite3.IntegrityError):
            one.run(f"INSERT INTO {table} (name, value) VALUES ('b', '1'), ('a', '2')")

        assert not first.in_transaction

        two.run(f"INSERT INTO {table} (name, value) VALUES ('c', '1')")

        assert one.column(f"SELECT name FROM {table} ORDER BY name") == ["a", "c"]
    finally:
        first.close()
        second.close()


# -- Opening the transaction of atomically() ---------------------------------


@pytest.mark.parametrize("level", ["legacy default", "DEFERRED", "IMMEDIATE"])
def test_opens_the_transaction_before_the_first_read(
    tmp_path: Path, level: Literal["legacy default", "DEFERRED", "IMMEDIATE"]
) -> None:
    path = str(tmp_path / "shared.db")
    first = (
        sqlite3.connect(path, check_same_thread=False)
        if level == "legacy default"
        else sqlite3.connect(path, check_same_thread=False, isolation_level=level)
    )
    second = sqlite3.connect(path, check_same_thread=False, timeout=0)

    try:
        db = create(first)
        other = Database(second, db.prefix)
        table = db.table("settings")

        def read_then_write() -> object:
            assert first.in_transaction
            seen = db.value(f"SELECT COUNT(*) FROM {table}")
            # The read holds SQLite's shared lock, so no one can write
            # between it and this transaction's own write.
            with pytest.raises(sqlite3.OperationalError, match="locked"):
                other.run(f"INSERT INTO {table} (name, value) VALUES ('x', '1')")
            db.run(f"INSERT INTO {table} (name, value) VALUES ('a', ?)", (str(seen),))
            return seen

        assert db.atomically(read_then_write) == 0
        assert not first.in_transaction
        assert db.value(f"SELECT value FROM {table} WHERE name = 'a'") == "0"
    finally:
        first.close()
        second.close()


def test_joins_a_transaction_sqlite_has_already_opened() -> None:
    # autocommit=False (Python 3.12+) keeps a transaction open at all times.
    connection = sqlite3.connect(":memory:", autocommit=False)

    try:
        db = create(connection)
        db.atomically(lambda: db.run(f"DELETE FROM {db.table('settings')}"))

        assert connection.in_transaction
    finally:
        connection.close()


# -- Telling the driver's autocommit mode and paramstyle ----------------------


def test_requires_a_subclassed_sqlite_connection_not_to_autocommit_either() -> None:
    class AppConnection(sqlite3.Connection):
        pass

    AppConnection.__module__ = "app.db"
    connection = sqlite3.connect(":memory:", factory=AppConnection, isolation_level=None)

    try:
        with pytest.raises(ValueError, match="must not be in autocommit mode"):
            Database(connection, dialect=Dialect.SQLITE)
    finally:
        connection.close()


def test_reads_the_autocommit_mode_of_mysqlclient_from_get_autocommit() -> None:
    class MySqlClientConnection(ScriptedConnection):
        def __init__(self, on: bool | None) -> None:
            super().__init__()
            self.on = on

        def autocommit(self, on: bool) -> None:
            self.on = on

    class Readable(MySqlClientConnection):
        def get_autocommit(self) -> bool | None:
            return self.on

    with pytest.raises(ValueError, match="must not be in autocommit mode"):
        Database(Readable(on=True), dialect=Dialect.MY_SQL)

    assert Database(Readable(on=False), dialect=Dialect.MY_SQL).dialect is Dialect.MY_SQL
    # Without get_autocommit() there is nothing to read.
    assert Database(MySqlClientConnection(on=True), dialect=Dialect.MY_SQL).prefix == "shieldon_"


def test_takes_the_paramstyle_of_a_driver_whose_db_api_module_is_a_subpackage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # MySQL Connector: paramstyle is in mysql.connector, the connection class in
    # mysql.connector.connection, and the "mysql" namespace package has none.
    package = types.ModuleType("fakevendor")
    driver = types.ModuleType("fakevendor.connector")
    driver.paramstyle = "pyformat"  # type: ignore[attr-defined]
    module = types.ModuleType("fakevendor.connector.connection")
    monkeypatch.setitem(sys.modules, "fakevendor", package)
    monkeypatch.setitem(sys.modules, "fakevendor.connector", driver)
    monkeypatch.setitem(sys.modules, "fakevendor.connector.connection", module)

    class VendorConnection(ScriptedConnection):
        pass

    VendorConnection.__module__ = "fakevendor.connector.connection"
    connection = VendorConnection()

    Database(connection, dialect=Dialect.MY_SQL).run("SELECT ?", ("x",))

    assert connection.executed == [("SELECT %s", ("x",))]
