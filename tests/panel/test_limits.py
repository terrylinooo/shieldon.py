"""The rate limits' counters (in memory and in SQL), the limiter and the sign-in throttle."""

import sqlite3
from collections.abc import Iterator

import pytest
from tests.fakes.databases import connect, random_prefix
from tests.fakes.scripted_connection import ScriptedConnection

from shieldon.access.permissions import Permissions
from shieldon.clock.frozen_clock import FrozenClock
from shieldon.contracts.sql_connection import SqlParams
from shieldon.enums.dialect import Dialect
from shieldon.enums.role import Role
from shieldon.panel.accounts.account import Account
from shieldon.panel.auth.login_throttle import LoginThrottle
from shieldon.panel.limits.in_memory_limit_store import InMemoryLimitStore
from shieldon.panel.limits.limit_store import LimitStore
from shieldon.panel.limits.rate_limiter import RateLimiter
from shieldon.panel.limits.sql_limit_store import SqlLimitStore
from shieldon.panel.storage.panel_schema import PanelSchema
from shieldon.storage.sql.database import Database


@pytest.fixture(params=["memory", "sqlite"])
def store(request: pytest.FixtureRequest) -> Iterator[LimitStore]:
    if request.param == "memory":
        yield InMemoryLimitStore()
        return

    connection: sqlite3.Connection = connect()
    db = Database(connection, random_prefix())
    PanelSchema(db).create()
    yield SqlLimitStore(db)
    PanelSchema(db).drop()
    connection.close()


def test_counts_hits_in_a_window_that_opens_at_the_first(store: LimitStore) -> None:
    assert store.read("k", 100) is None
    assert store.hit("k", 60, 100) == 1
    assert store.hit("k", 60, 130) == 2
    assert store.read("k", 159) == (2, 160)
    assert store.read("k", 160) is None
    assert store.hit("k", 60, 160) == 1
    assert store.read("k", 161) == (1, 220)
    assert store.read("other", 161) is None


def test_forgets_a_counter(store: LimitStore) -> None:
    store.hit("k", 60, 100)
    store.clear("k")
    store.clear("missing")

    assert store.read("k", 100) is None


def sql_store() -> tuple[SqlLimitStore, Database, sqlite3.Connection]:
    connection: sqlite3.Connection = connect()
    db = Database(connection, random_prefix())
    PanelSchema(db).create()

    return SqlLimitStore(db), db, connection


def test_the_sql_store_counts_a_row_another_process_inserted_after_it_looked() -> None:
    # Another process took the first hit on the key between this one's read
    # and its write: the upsert counts on that row instead of failing on it.
    store, db, connection = sql_store()
    table = db.table("panel_limits", ("panel_limits",))
    db.run(f"INSERT INTO {table} (id, hits, reset_at) VALUES (?, 1, ?)", ("k", 160))

    assert store.hit("k", 60, 100) == 2
    assert store.read("k", 100) == (2, 160)

    # An ended window, left there by another process, starts again.
    db.run(f"INSERT INTO {table} (id, hits, reset_at) VALUES (?, 7, ?)", ("old", 90))

    assert store.hit("old", 60, 100) == 1
    assert store.read("old", 100) == (1, 160)
    connection.close()


def test_the_sql_store_deletes_ended_windows_at_most_once_a_minute() -> None:
    store, db, connection = sql_store()
    table = db.table("panel_limits", ("panel_limits",))
    store.hit("a", 10, 100)
    store.hit("b", 10, 130)  # 30 seconds on: no sweep yet

    assert db.value(f"SELECT COUNT(*) FROM {table}") == 2

    store.hit("c", 10, 160)  # a minute on: "a" and "b" ended

    assert db.value(f"SELECT COUNT(*) FROM {table}") == 1
    assert store.prune(171) == 1
    connection.close()


@pytest.mark.parametrize(
    ("dialect", "conflict"),
    [
        (Dialect.MY_SQL, "ON DUPLICATE KEY UPDATE hits = IF(reset_at <= ?, 1, hits + 1),"),
        (Dialect.POSTGRE_SQL, "ON CONFLICT (id) DO UPDATE SET hits = CASE WHEN"),
    ],
)
def test_the_sql_store_hits_with_one_upsert_read_back_in_its_transaction(
    dialect: Dialect, conflict: str
) -> None:
    def answer(sql: str, params: SqlParams) -> list[dict[str, object]] | int:
        return [{"hits": 3}] if sql.startswith("SELECT hits") else 0

    connection = ScriptedConnection(answer)
    store = SqlLimitStore(Database(connection, dialect=dialect))

    assert store.hit("k", 60, 100) == 3

    prune, upsert, read = connection.statements()
    assert prune.startswith("DELETE FROM")
    assert prune.endswith("WHERE reset_at <= ?")
    assert conflict in upsert
    assert read.startswith("SELECT hits FROM")
    assert connection.executed[1][1] == ("k", 160, 100, 100)

    # Within the minute, no prune: the upsert and its read are one transaction.
    connection.executed.clear()
    connection.commits = 0

    assert store.hit("k", 60, 110) == 3
    assert [sql[:11] for sql in connection.statements()] == ["INSERT INTO", "SELECT hits"]
    assert connection.commits == 1


def test_the_memory_store_drops_ended_windows_once_a_minute() -> None:
    store = InMemoryLimitStore()
    store.hit("a", 10, 100)
    store.hit("b", 10, 130)  # 30 seconds on: no sweep yet

    assert len(store) == 2

    store.hit("c", 10, 160)  # a minute on: "a" and "b" ended

    assert len(store) == 1


def test_the_limiter_keeps_keys_hashed_and_says_when_a_window_ends() -> None:
    clock = FrozenClock(1000)
    store = InMemoryLimitStore()
    limiter = RateLimiter(store, clock)

    assert limiter.available_in("ada|127.0.0.1") == 0

    for _ in range(3):
        limiter.hit("ada|127.0.0.1", 60)

    assert limiter.too_many("ada|127.0.0.1", 3)
    assert not limiter.too_many("ada|127.0.0.1", 4)
    assert limiter.attempts("ada|127.0.0.1") == 3
    assert store.read("ada|127.0.0.1", 1000) is None  # kept under its SHA-256

    clock.advance(45)

    assert limiter.available_in("ada|127.0.0.1") == 15

    limiter.clear("ada|127.0.0.1")

    assert limiter.attempts("ada|127.0.0.1") == 0


def account(account_id: int) -> Account:
    return Account(account_id, f"a{account_id}", "A", Role.VIEWER, Permissions.none(), False,
                   None, None, 0)  # fmt: skip


def test_counts_wrong_passwords_by_username_and_address_and_by_address() -> None:
    clock = FrozenClock(1000)
    throttle = LoginThrottle(RateLimiter(InMemoryLimitStore(), clock))

    for _ in range(5):
        throttle.failed_password("192.0.2.1", " Vera ")

    assert throttle.password_wait("192.0.2.1", "vera") == 60
    assert throttle.password_wait("192.0.2.2", "vera") == 0  # elsewhere, the account still works

    throttle.passed("192.0.2.1", "vera")

    assert throttle.password_wait("192.0.2.1", "vera") == 0

    for index in range(15):
        throttle.failed_password("192.0.2.1", f"user{index}")

    clock.advance(30)

    # Twenty from one address, whatever the usernames.
    assert throttle.password_wait("192.0.2.1", "someone") == 30


def test_counts_wrong_codes_by_account_and_address_and_by_account() -> None:
    clock = FrozenClock(1000)
    throttle = LoginThrottle(RateLimiter(InMemoryLimitStore(), clock))
    ada = account(1)

    for address in range(15):
        throttle.failed_code(f"192.0.2.{address}", ada)

    # Fifteen in fifteen minutes from every address together.
    assert throttle.code_wait("198.51.100.1", ada) == 900
    assert throttle.code_wait("198.51.100.1", account(2)) == 0

    throttle.passed_code("192.0.2.0", ada)

    assert throttle.code_wait("192.0.2.1", ada) == 0

    for _ in range(5):
        throttle.failed_code("192.0.2.1", ada)

    assert throttle.code_wait("192.0.2.1", ada) == 60
    assert throttle.code_wait("192.0.2.2", ada) == 0
