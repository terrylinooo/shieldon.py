"""PdoStoresTest.php: every store contract on the SQL stores.

The contracts run on SQLite, and, as in PHP, on MySQL and PostgreSQL when
a DSN is set and a driver is installed (tests/fakes/databases.py). Their
drivers are not in Python's standard library, so the SQL that differs for
them is also checked on a ScriptedConnection at the end of this file.
"""

import hashlib
import sqlite3
from collections.abc import Callable, Iterator
from datetime import timedelta
from pathlib import Path

import pytest
from tests.contracts.component_repository_contract import ComponentRepositoryContract, sample
from tests.contracts.counter_store_contract import CounterStoreContract
from tests.contracts.edge_state_repository_contract import EdgeStateRepositoryContract
from tests.contracts.log_repository_contract import LogRepositoryContract
from tests.contracts.rule_repository_contract import RuleRepositoryContract
from tests.contracts.settings_repository_contract import SettingsRepositoryContract
from tests.fakes.databases import configured, connect, create, open_connection
from tests.fakes.scripted_connection import Answer, Responder, ScriptedConnection

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.contracts.sql_connection import SqlConnection, SqlParams
from shieldon.enums.dialect import Dialect
from shieldon.enums.reason import Reason
from shieldon.rules.rule import Rule
from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_component_repository import SqlComponentRepository
from shieldon.storage.sql.sql_counter_store import SqlCounterStore
from shieldon.storage.sql.sql_edge_state_repository import SqlEdgeStateRepository
from shieldon.storage.sql.sql_log_repository import SqlLogRepository
from shieldon.storage.sql.sql_rule_repository import SqlRuleRepository
from shieldon.storage.sql.sql_schema import SqlSchema
from shieldon.storage.sql.sql_settings_repository import SqlSettingsRepository


@pytest.fixture
def connection() -> Iterator[sqlite3.Connection]:
    opened = connect()
    yield opened
    opened.close()


@pytest.fixture
def db(connection: SqlConnection) -> Iterator[Database]:
    database = create(connection)
    yield database
    SqlSchema(database).drop()


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock(1_700_000_000)


@pytest.fixture
def store(db: Database, clock: FrozenClock) -> SqlCounterStore:
    return SqlCounterStore(db, clock)


@pytest.fixture
def rules(db: Database, clock: FrozenClock) -> SqlRuleRepository:
    return SqlRuleRepository(db, clock)


@pytest.fixture
def logs(db: Database) -> SqlLogRepository:
    return SqlLogRepository(db)


@pytest.fixture
def settings(db: Database) -> SqlSettingsRepository:
    return SqlSettingsRepository(db)


@pytest.fixture
def edge_state(db: Database) -> SqlEdgeStateRepository:
    return SqlEdgeStateRepository(db)


class OnEveryDialect:
    """Runs the tests of a class on every dialect that is configured (PHP: TestDatabases)."""

    @pytest.fixture(params=configured())
    def connection(self, request: pytest.FixtureRequest) -> Iterator[SqlConnection]:
        opened = open_connection(str(request.param))
        assert opened is not None
        yield opened
        opened.close()  # type: ignore[attr-defined]


class TestCounters(OnEveryDialect, CounterStoreContract):
    pass


class TestRules(OnEveryDialect, RuleRepositoryContract):
    pass


class TestLogs(OnEveryDialect, LogRepositoryContract):
    pass


class TestSettings(OnEveryDialect, SettingsRepositoryContract):
    pass


class TestEdgeState(OnEveryDialect, EdgeStateRepositoryContract):
    pass


class TestComponents(OnEveryDialect, ComponentRepositoryContract):
    @pytest.fixture
    def components(self, db: Database, clock: FrozenClock) -> SqlComponentRepository:
        return SqlComponentRepository(db, clock)

    @pytest.fixture
    def broken(self, db: Database) -> Callable[[int], None]:
        def put(id: int) -> None:
            db.run(
                f"INSERT INTO {db.table('components')} (id, name, description, "
                f"{db.dialect.quote('match')}, action, conditions, created_at, updated_at) "
                "VALUES (?, 'Broken', '', 'any', 'x', '[]', 0, 0)",
                (id,),
            )
            db.connection.commit()

        return put


def test_reads_a_component_whose_conditions_are_not_json_as_one_that_does_not_fit(
    db: Database, clock: FrozenClock
) -> None:
    components = SqlComponentRepository(db, clock)
    components.add(sample())
    db.run(f"UPDATE {db.table('components')} SET conditions = '{{nope'")
    db.connection.commit()

    assert list(components.survey()[1]) == [1]


def test_keeps_a_component_s_times_as_unix_seconds_and_reads_the_system_clock_by_default(
    db: Database, clock: FrozenClock
) -> None:
    SqlComponentRepository(db, clock).add(sample())
    SqlComponentRepository(db).add(sample())
    times = db.rows(f"SELECT created_at, updated_at FROM {db.table('components')} ORDER BY id")

    assert times[0] == {"created_at": 1_700_000_000, "updated_at": 1_700_000_000}
    assert Database.int_of(times[1]["created_at"]) > 1_700_000_000


def test_reads_a_stored_setting_that_is_not_valid_json_as_null(
    db: Database, settings: SqlSettingsRepository
) -> None:
    db.run(
        f"INSERT INTO {db.table('settings')} (name, value) VALUES (?, ?)", ("broken", '{"cut off')
    )

    assert settings.get("broken", "default") is None
    assert settings.all() == {"broken": None}


def test_creates_its_tables_idempotently(
    db: Database, rules: SqlRuleRepository, clock: FrozenClock
) -> None:
    rules.save(Rule.allow("192.0.2.1", clock.now()))

    SqlSchema(db).create()

    assert rules.count() == 1


def test_adds_an_index_a_newer_version_brings_to_a_table_there_is(db: Database) -> None:
    index = db.name("rules", "_type_reason_created_at_index")
    db.run(f"DROP INDEX {db.dialect.quote(index)}")

    SqlSchema(db).create()
    SqlSchema(db).create()

    count = db.value(
        "SELECT COUNT(*) FROM sqlite_master WHERE type = 'index' AND name = ?", (index,)
    )

    assert Database.int_of(count) > 0


def test_stores_pool_members_as_hashes_never_as_given(db: Database, store: SqlCounterStore) -> None:
    store.touch("p", "secret-session-id", 60)

    members = db.column(f"SELECT member FROM {db.table('pool_members')}")

    assert members == [hashlib.sha256(b"secret-session-id").hexdigest()]


def test_prunes_expired_counters_and_pool_members(
    store: SqlCounterStore, clock: FrozenClock
) -> None:
    store.increment("short", 10)
    store.increment("long", 100)
    store.touch("p", "alice", 10)
    store.touch("p", "bob", 100)
    clock.advance(10)

    assert store.prune() == 1

    clock.advance(1)

    assert store.prune() == 1
    assert store.get("long") == 1
    assert store.touch("p", "bob", 100) == 1


def test_counts_each_increment_once_across_connections(
    db: Database, clock: FrozenClock, tmp_path: Path
) -> None:
    # An in-memory SQLite database belongs to one connection, so SQLite
    # shares a file here.
    path = str(tmp_path / "shared.db")
    first, second = connect(path), connect(path)

    try:
        one = SqlCounterStore(create(first, db.prefix), clock)
        two = SqlCounterStore(Database(second, db.prefix), clock)

        for i in range(1, 11):
            assert (one if i % 2 == 0 else two).increment("shared", 60) == i

        assert two.touch("p", "alice", 60) == 1
        assert one.touch("p", "bob", 60) == 2
        assert two.touch("p", "alice", 60) == 1
    finally:
        first.close()
        second.close()


def test_counts_each_attempt_once_across_connections(
    db: Database, clock: FrozenClock, tmp_path: Path
) -> None:
    path = str(tmp_path / "shared.db")
    first, second = connect(path), connect(path)

    try:
        one = SqlRuleRepository(create(first, db.prefix), clock)
        two = SqlRuleRepository(Database(second, db.prefix), clock)
        now = clock.now()
        one.save(
            Rule.temporary_deny(
                "192.0.2.1", Reason.MINUTELY_LIMIT, now, now + timedelta(seconds=3600)
            )
        )

        for i in range(1, 11):
            assert (one if i % 2 == 0 else two).record_attempt("192.0.2.1", 5, 1800) == i

        found = one.find("192.0.2.1")
        assert found is not None
        assert found.attempts == 10
    finally:
        first.close()
        second.close()


# -- Python only: the stores read the system clock by default ---------------


def test_the_counter_store_and_rule_repository_read_the_system_clock_by_default(
    db: Database,
) -> None:
    store = SqlCounterStore(db)
    rules = SqlRuleRepository(db)

    assert store.increment("a", 60) == 1
    assert store.get("a") == 1

    rules.save(Rule.deny("192.0.2.1", Reason.MANUAL_BAN, FrozenClock(1_700_000_000).now()))

    assert rules.find("192.0.2.1") is not None


# -- The SQL of MySQL and PostgreSQL, on a scripted connection ---------------


def scripted(dialect: Dialect, respond: dict[str, Answer]) -> tuple[Database, ScriptedConnection]:
    """A Database whose statements answer with the first answer whose key they contain."""

    def answer(sql: str, params: SqlParams) -> Answer:
        return next((value for key, value in respond.items() if key in sql), 0)

    connection = ScriptedConnection(answer)

    return Database(connection, dialect=dialect), connection


def test_increments_on_my_sql_through_last_insert_id(clock: FrozenClock) -> None:
    db, connection = scripted(Dialect.MY_SQL, {"SELECT LAST_INSERT_ID()": [{"id": 3}]})

    assert SqlCounterStore(db, clock).increment("a", 60) == 3

    upsert, read = connection.statements()
    assert "VALUES (?, LAST_INSERT_ID(1), ?) ON DUPLICATE KEY UPDATE" in upsert
    assert "value = LAST_INSERT_ID(IF(expires_at <= ?, 1, value + 1))" in upsert
    assert connection.executed[0][1] == ("a", 1_700_000_060, 1_700_000_000, 1_700_000_000)
    assert read == "SELECT LAST_INSERT_ID()"
    # The upsert and its read share one transaction.
    assert connection.commits == 1


def test_increments_on_postgre_sql_with_returning(clock: FrozenClock) -> None:
    db, connection = scripted(Dialect.POSTGRE_SQL, {"RETURNING value": [{"value": 4}]})

    assert SqlCounterStore(db, clock).increment("a", 60) == 4

    (upsert,) = connection.statements()
    assert upsert.startswith('INSERT INTO "shieldon_counters" (name, value, expires_at)')
    assert "ON CONFLICT (name) DO UPDATE SET" in upsert
    assert upsert.endswith(" RETURNING value")


def test_records_an_attempt_on_postgre_sql_with_returning(clock: FrozenClock) -> None:
    db, connection = scripted(Dialect.POSTGRE_SQL, {"RETURNING attempts": [{"attempts": 2}]})

    assert SqlRuleRepository(db, clock).record_attempt("192.0.2.1", 5, 1800) == 2

    (update,) = connection.statements()
    assert update.startswith('UPDATE "shieldon_rules" SET')
    assert update.endswith(" RETURNING attempts")


def lacking(index: str) -> Responder:
    """MySQL's answers when only ``index`` is missing from information_schema."""

    def answer(sql: str, params: SqlParams) -> Answer:
        if "information_schema.statistics" not in sql:
            return 0
        return [{"n": 0 if index in params else 1}]

    return answer


def test_adds_the_indexes_a_my_sql_table_there_is_lacks() -> None:
    missing = "shieldon_rules_type_reason_created_at_index"
    connection = ScriptedConnection(lacking(missing))

    SqlSchema(Database(connection, dialect=Dialect.MY_SQL)).create()

    statements = connection.statements()
    tables = [sql for sql in statements if sql.startswith("CREATE TABLE IF NOT EXISTS")]
    indexes = [sql for sql in statements if sql.startswith("CREATE ") and sql not in tables]

    assert len(tables) == len(Database.TABLES)
    assert all("ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin" in sql for sql in tables)
    assert "KEY `shieldon_rules_type_created_at_index` (type, created_at)" in tables[0]
    assert indexes == [f"CREATE INDEX `{missing}` ON `shieldon_rules` (type, reason, created_at)"]


def test_adds_a_missing_unique_my_sql_index_as_unique() -> None:
    connection = ScriptedConnection(lacking("shieldon_pool_members_pool_member_unique"))

    SqlSchema(Database(connection, dialect=Dialect.MY_SQL)).create()

    assert [sql for sql in connection.statements() if sql.startswith("CREATE UNIQUE")] == [
        "CREATE UNIQUE INDEX `shieldon_pool_members_pool_member_unique`"
        " ON `shieldon_pool_members` (pool, member)"
    ]


def test_hashes_a_member_or_key_holding_a_lone_surrogate(
    db: Database, store: SqlCounterStore
) -> None:
    assert store.touch("p", "a\ud800", 60) == 1
    assert store.touch("p", "a\ud800", 60) == 1
    assert store.touch("p", "a\udcff", 60) == 2

    members = db.column(f"SELECT member FROM {db.table('pool_members')}")

    assert set(members) == {
        hashlib.sha256(b"a\xed\xa0\x80").hexdigest(),
        hashlib.sha256(b"a\xff").hexdigest(),
    }

    long_key = "\ud800" * 100
    assert store.increment(long_key, 60) == 1
    assert store.get(long_key) == 1
