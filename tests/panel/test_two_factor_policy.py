"""The roles that must use two-factor authentication: in memory and in SQL."""

import sqlite3
from collections.abc import Iterator

import pytest
from tests.fakes.databases import connect, random_prefix

from shieldon.access.permissions import Permissions
from shieldon.enums.role import Role
from shieldon.panel.accounts.account import Account
from shieldon.panel.auth.in_memory_two_factor_policy_store import InMemoryTwoFactorPolicyStore
from shieldon.panel.auth.sql_two_factor_policy_store import NAME, SqlTwoFactorPolicyStore
from shieldon.panel.auth.two_factor_policy import TwoFactorPolicy
from shieldon.panel.auth.two_factor_policy_store import TwoFactorPolicyStore
from shieldon.panel.storage.panel_schema import PANEL_TABLES, PanelSchema
from shieldon.storage.sql.database import Database


@pytest.fixture
def db() -> Iterator[Database]:
    connection: sqlite3.Connection = connect()
    database = Database(connection, random_prefix())
    PanelSchema(database).create()
    yield database
    connection.close()


@pytest.fixture(params=["memory", "sqlite"])
def store(request: pytest.FixtureRequest, db: Database) -> TwoFactorPolicyStore:
    return (
        InMemoryTwoFactorPolicyStore()
        if request.param == "memory"
        else (SqlTwoFactorPolicyStore(db))
    )


def test_requires_no_role_until_told_then_the_roles_in_order(store: TwoFactorPolicyStore) -> None:
    assert store.roles() == []

    store.put([Role.VIEWER, Role.OWNER, Role.OWNER], 1)

    assert store.roles() == [Role.OWNER, Role.VIEWER]

    store.put([], 2)

    assert store.roles() == []


def test_says_whether_an_account_s_role_must_use_it() -> None:
    policy = TwoFactorPolicy(InMemoryTwoFactorPolicyStore([Role.ADMIN]))
    alan = Account(2, "alan", "Alan", Role.ADMIN, Permissions.none(), False, None, None, 0)
    vera = Account(4, "vera", "Vera", Role.VIEWER, Permissions.none(), False, None, None, 0)

    assert policy.requires(alan)
    assert not policy.requires(vera)
    assert policy.store.roles() == [Role.ADMIN]


@pytest.mark.parametrize("content", ["not json", '{"admin": true}', '["root", "admin"]'])
def test_reads_what_it_cannot_understand_as_no_role_or_drops_it(db: Database, content: str) -> None:
    table = db.table("panel_files", PANEL_TABLES)
    db.run(
        f"INSERT INTO {table} (name, type, content, updated_at) VALUES (?, ?, ?, ?)",
        (NAME, "application/json", content, 1),
    )

    roles = SqlTwoFactorPolicyStore(db).roles()

    assert roles == ([Role.ADMIN] if content.startswith("[") else [])
