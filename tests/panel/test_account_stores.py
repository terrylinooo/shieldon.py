"""Every AccountStore keeps accounts alike: in memory and in SQL."""

import sqlite3
from collections.abc import Iterator, Sequence

import pytest
from tests.fakes.databases import connect, random_prefix
from tests.fakes.panels import FAST_HASHER, seed_accounts

from shieldon.access.permissions import Permissions
from shieldon.contracts.sql_connection import SqlValue
from shieldon.enums.dialect import Dialect
from shieldon.enums.role import Role
from shieldon.panel.accounts.account_store import AccountStore
from shieldon.panel.accounts.in_memory_account_store import InMemoryAccountStore
from shieldon.panel.accounts.new_account import NewAccount
from shieldon.panel.accounts.sql_account_store import SqlAccountStore
from shieldon.panel.accounts.two_factor_record import TwoFactorRecord
from shieldon.panel.storage.panel_schema import PANEL_TABLES, PanelSchema
from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_schema import SqlSchema


@pytest.fixture
def connection() -> Iterator[sqlite3.Connection]:
    opened = connect()
    yield opened
    opened.close()


@pytest.fixture(params=["memory", "sqlite"])
def store(request: pytest.FixtureRequest, connection: sqlite3.Connection) -> Iterator[AccountStore]:
    if request.param == "memory":
        yield InMemoryAccountStore()
        return

    db = Database(connection, random_prefix())
    schema = PanelSchema(db)
    schema.create()
    schema.create()  # idempotent
    yield SqlAccountStore(db)
    schema.drop()


def new(username: str, role: Role = Role.VIEWER) -> NewAccount:
    return NewAccount(
        username, username.title(), FAST_HASHER.hash("a long password"), role, role.grant()
    )


def test_numbers_accounts_from_one_and_finds_them(store: AccountStore) -> None:
    assert store.insert(new("Ada", Role.OWNER), 100) == 1
    assert store.insert(new("alan", Role.ADMIN), 200) == 2

    ada = store.find(1)

    assert ada is not None
    assert ada.username == "ada"
    assert ada.name == "Ada"
    assert ada.role is Role.OWNER
    assert ada.permissions.equals(Permissions.all())
    assert ada.created_at == 100
    assert not ada.two_factor
    assert ada.last_login_at is None
    assert ada.last_login_ip is None
    assert not ada.is_custom()
    assert store.find_by_username("ADA") == ada
    assert store.find(3) is None
    assert store.find_by_username("nobody") is None


def test_lists_accounts_by_username_and_counts_owners(store: AccountStore) -> None:
    store.insert(new("zed", Role.OWNER), 1)
    store.insert(new("amy"), 1)
    store.insert(new("max", Role.OWNER), 1)

    assert [account.username for account in store.all()] == ["amy", "max", "zed"]
    assert store.owners() == 2


def test_refuses_a_username_taken_in_any_case(store: AccountStore) -> None:
    store.insert(new("ada"), 1)

    with pytest.raises(ValueError, match=r'^The username "ada" is taken'):
        store.insert(new("ADA"), 2)


def test_updates_name_role_and_permissions(store: AccountStore) -> None:
    account_id = store.insert(new("vera"), 1)
    chosen = Permissions.of(["rules:view"])
    store.update(account_id, "Vera V.", Role.OPERATOR, chosen, 2)
    store.update(99, "Nobody", Role.OWNER, chosen, 2)

    vera = store.find(account_id)

    assert vera is not None
    assert (vera.name, vera.role) == ("Vera V.", Role.OPERATOR)
    assert vera.permissions.equals(chosen)
    assert vera.is_custom()
    assert store.find(99) is None


def test_keeps_the_password_hash_apart(store: AccountStore) -> None:
    account_id = store.insert(new("ada"), 1)
    first = store.password(account_id)

    assert first is not None
    assert FAST_HASHER.verify("a long password", first)

    store.set_password(account_id, "$pbkdf2-sha256$i=1$new", 2)
    store.set_password(99, "$pbkdf2-sha256$i=1$other", 2)

    assert store.password(account_id) == "$pbkdf2-sha256$i=1$new"
    assert store.password(99) is None


def test_keeps_the_second_factor(store: AccountStore) -> None:
    account_id = store.insert(new("ada"), 1)

    assert store.two_factor(account_id) == TwoFactorRecord()
    assert store.two_factor(99) == TwoFactorRecord()

    begun = TwoFactorRecord(secret="sealed")  # noqa: S106 -- a sample
    store.set_two_factor(account_id, begun, 2)
    store.set_two_factor(99, begun, 2)

    assert store.two_factor(account_id) == begun
    assert store.find(account_id) is not None
    assert not store.find(account_id).two_factor  # type: ignore[union-attr]

    confirmed = TwoFactorRecord("sealed", 3, ("hash-1", "hash-2"), 7)
    store.set_two_factor(account_id, confirmed, 3)

    assert store.two_factor(account_id) == confirmed
    assert store.find(account_id).two_factor  # type: ignore[union-attr]

    store.set_two_factor(account_id, TwoFactorRecord(), 4)

    assert store.two_factor(account_id) == TwoFactorRecord()


def test_uses_each_time_step_once(store: AccountStore) -> None:
    account_id = store.insert(new("ada"), 1)

    assert store.use_step(account_id, 10)
    assert not store.use_step(account_id, 10)
    assert not store.use_step(account_id, 9)
    assert store.use_step(account_id, 11)
    assert store.two_factor(account_id).last_step == 11
    assert not store.use_step(99, 12)


def test_swaps_the_recovery_codes_only_from_what_they_were(store: AccountStore) -> None:
    account_id = store.insert(new("ada"), 1)
    store.set_two_factor(account_id, TwoFactorRecord("sealed", 1, ("a", "b")), 1)

    assert store.swap_recovery(account_id, ("a", "b"), ("b",))
    assert not store.swap_recovery(account_id, ("a", "b"), ())
    assert store.two_factor(account_id).recovery == ("b",)
    assert store.swap_recovery(account_id, ("b",), ())
    assert store.two_factor(account_id).recovery == ()
    assert not store.swap_recovery(99, (), ("x",))


def test_records_the_last_sign_in(store: AccountStore) -> None:
    account_id = store.insert(new("ada"), 1)
    store.record_login(account_id, 50, "192.0.2.7")
    store.record_login(99, 50, "192.0.2.8")

    ada = store.find(account_id)

    assert ada is not None
    assert (ada.last_login_at, ada.last_login_ip) == (50, "192.0.2.7")


def test_loads_the_contract_seed(store: AccountStore) -> None:
    seed_accounts(store)

    ada, alan, otto, vera, nora = (store.find(account_id) for account_id in range(1, 6))

    assert ada is not None
    assert ada.two_factor
    assert alan is not None
    assert not alan.two_factor
    assert otto is not None
    assert not otto.two_factor
    assert vera is not None
    assert not vera.is_custom()
    assert nora is not None
    assert nora.is_custom()
    assert nora.permissions.to_list() == []


def test_an_unknown_stored_role_reads_as_a_viewer(connection: sqlite3.Connection) -> None:
    db = Database(connection, random_prefix())
    PanelSchema(db).create()
    store = SqlAccountStore(db)
    account_id = store.insert(new("ada", Role.OWNER), 1)
    table = db.table("panel_users", PANEL_TABLES)
    db.run(
        f"UPDATE {table} SET role = 'root', permissions = '{{}}' WHERE id = ?",
        (account_id,),
    )
    db.run(
        f"UPDATE {table} SET two_factor_recovery_codes = '{{}}' WHERE id = ?",
        (account_id,),
    )

    ada = store.find(account_id)

    assert ada is not None
    assert ada.role is Role.VIEWER
    assert ada.permissions.to_list() == []
    assert store.two_factor(account_id).recovery == ()


@pytest.mark.parametrize("dialect", list(Dialect))
def test_writes_the_schema_of_every_dialect(
    connection: sqlite3.Connection, dialect: Dialect
) -> None:
    sql = "\n".join(PanelSchema(Database(connection, "app_", dialect=dialect)).statements())

    assert "app_panel_users" in sql
    assert "app_users" not in sql
    assert "app_panel_sessions" in sql

    if dialect is Dialect.MY_SQL:
        assert "UNIQUE KEY `app_panel_users_username_unique` (username)" in sql
        assert "AUTO_INCREMENT" in sql
    else:
        assert "CREATE UNIQUE INDEX IF NOT EXISTS" in sql
        assert ('COLLATE "C"' in sql) is (dialect is Dialect.POSTGRE_SQL)


# The PHP package's Laravel migration makes "shieldon_users", and a Python
# app and a PHP app may share one database: neither may see the other's
# accounts.
def test_keeps_apart_from_the_php_accounts_in_a_shared_database(
    connection: sqlite3.Connection,
) -> None:
    db = Database(connection)
    SqlSchema(db).create()
    connection.execute(
        "CREATE TABLE shieldon_users (id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "username VARCHAR(64) NOT NULL UNIQUE, name VARCHAR(100) NOT NULL, "
        "password VARCHAR(255) NOT NULL, role VARCHAR(16) NOT NULL, permissions TEXT NOT NULL, "
        "two_factor_secret TEXT NULL, two_factor_confirmed_at BIGINT NULL, "
        "two_factor_recovery_codes TEXT NULL, two_factor_last_step BIGINT NULL, "
        "last_login_at BIGINT NULL, last_login_ip VARCHAR(45) NULL, "
        "created_at BIGINT NOT NULL, updated_at BIGINT NOT NULL)"
    )
    php_hash = "$2y$12$" + "a" * 53
    connection.execute(
        "INSERT INTO shieldon_users (username, name, password, role, permissions, "
        "created_at, updated_at) VALUES ('phpadmin', 'PHP', ?, 'owner', '[]', 1, 1)",
        (php_hash,),
    )
    connection.commit()

    PanelSchema(db).create()
    store = SqlAccountStore(db)

    assert store.all() == []
    assert store.find_by_username("phpadmin") is None
    assert store.owners() == 0

    account_id = store.insert(new("phpadmin", Role.OWNER), 1)
    store.set_password(account_id, FAST_HASHER.hash("another long password"), 2)
    PanelSchema(db).drop()

    assert connection.execute("SELECT username, password FROM shieldon_users").fetchall() == [
        ("phpadmin", php_hash)
    ]
    assert db.value(f"SELECT COUNT(*) FROM {db.table('rules')}") == 0


@pytest.mark.parametrize("stored", ['["a","b"]', '["a", "b"]', '[ "a" ,"b" ]'])
def test_swaps_recovery_codes_another_port_wrote_in_its_own_json(
    connection: sqlite3.Connection, stored: str
) -> None:
    db = Database(connection, random_prefix())
    PanelSchema(db).create()
    store = SqlAccountStore(db)
    account_id = store.insert(new("ada"), 1)
    store.set_two_factor(account_id, TwoFactorRecord("sealed", 1, ("x",)), 1)
    table = db.table("panel_users", PANEL_TABLES)
    db.run(f"UPDATE {table} SET two_factor_recovery_codes = ? WHERE id = ?", (stored, account_id))

    assert store.swap_recovery(account_id, ("a", "b"), ("b",))
    assert (
        db.value(f"SELECT two_factor_recovery_codes FROM {table} WHERE id = ?", (account_id,))
        == '["b"]'
    )


def test_swaps_no_recovery_codes_that_changed_between_its_read_and_its_write(
    connection: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = Database(connection, random_prefix())
    PanelSchema(db).create()
    store = SqlAccountStore(db)
    account_id = store.insert(new("ada"), 1)
    store.set_two_factor(account_id, TwoFactorRecord("sealed", 1, ("a", "b")), 1)
    table = db.table("panel_users", PANEL_TABLES)
    read = Database.value

    def used_meanwhile(self: Database, sql: str, params: Sequence[SqlValue | bool] = ()) -> object:
        stored = read(self, sql, params)
        monkeypatch.setattr(Database, "value", read)
        db.run(
            f"UPDATE {table} SET two_factor_recovery_codes = ? WHERE id = ?", ('["b"]', account_id)
        )
        return stored

    monkeypatch.setattr(Database, "value", used_meanwhile)

    assert not store.swap_recovery(account_id, ("a", "b"), ("a",))
    assert store.two_factor(account_id).recovery == ("b",)


def test_deletes_an_account_and_nothing_for_one_that_is_gone(store: AccountStore) -> None:
    store.insert(new("ada", Role.OWNER), 1)
    store.insert(new("alan"), 1)

    store.delete(2)
    store.delete(2)
    store.delete(99)

    assert [account.username for account in store.all()] == ["ada"]
    assert store.find(2) is None
    assert store.password(2) is None
