"""build(): every store a configuration chooses, on every driver, and what it builds on them.

MySQL and PostgreSQL run on a ScriptedConnection always, and on a server
when tests/fakes/databases.py has one (SHIELDON_TEST_{MYSQL,PGSQL}_DSN and
a driver), as the SQL store tests do.
"""

import sqlite3
import stat
from collections.abc import Iterator
from pathlib import Path

import pytest
from tests.fakes.array_cache import ArrayCache
from tests.fakes.databases import configured, open_connection, random_prefix
from tests.fakes.panels import FAST_HASHER, SECRET_KEY
from tests.fakes.recording_audit import RecordingAudit
from tests.fakes.scripted_connection import ScriptedConnection

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.config import (
    ConfigError,
    CountersConfig,
    DatabaseConfig,
    PanelConfig,
    SessionsConfig,
    Setup,
    ShieldonConfig,
    build,
)
from shieldon.contracts.sql_connection import SqlConnection
from shieldon.enums.action import Action
from shieldon.enums.dialect import Dialect
from shieldon.enums.panel_locale import PanelLocale
from shieldon.enums.reason import Reason
from shieldon.enums.role import Role
from shieldon.firewall import Firewall
from shieldon.http.visitor_factory import VisitorFactory
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.visitor import Visitor
from shieldon.panel.accounts.in_memory_account_store import InMemoryAccountStore
from shieldon.panel.accounts.new_account import NewAccount
from shieldon.panel.accounts.sql_account_store import SqlAccountStore
from shieldon.panel.asgi import AsgiPanel
from shieldon.panel.auth.in_memory_two_factor_policy_store import InMemoryTwoFactorPolicyStore
from shieldon.panel.auth.sql_two_factor_policy_store import SqlTwoFactorPolicyStore
from shieldon.panel.limits.in_memory_limit_store import InMemoryLimitStore
from shieldon.panel.limits.sql_limit_store import SqlLimitStore
from shieldon.panel.sessions.cache_session_store import CacheSessionStore
from shieldon.panel.sessions.in_memory_session_store import InMemorySessionStore
from shieldon.panel.sessions.panel_session import PanelSession
from shieldon.panel.sessions.sql_session_store import SqlSessionStore
from shieldon.panel.storage.panel_schema import PanelSchema
from shieldon.panel.wsgi import WsgiPanel
from shieldon.probes.static_app_routes import StaticAppRoutes
from shieldon.rules.rule import Rule
from shieldon.storage.cache.cache_counter_store import CacheCounterStore
from shieldon.storage.in_memory_component_repository import InMemoryComponentRepository
from shieldon.storage.in_memory_counter_store import InMemoryCounterStore
from shieldon.storage.in_memory_edge_state_repository import InMemoryEdgeStateRepository
from shieldon.storage.in_memory_log_repository import InMemoryLogRepository
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository
from shieldon.storage.in_memory_settings_repository import InMemorySettingsRepository
from shieldon.storage.sql.sql_component_repository import SqlComponentRepository
from shieldon.storage.sql.sql_counter_store import SqlCounterStore
from shieldon.storage.sql.sql_edge_state_repository import SqlEdgeStateRepository
from shieldon.storage.sql.sql_log_repository import SqlLogRepository
from shieldon.storage.sql.sql_rule_repository import SqlRuleRepository
from shieldon.storage.sql.sql_schema import SqlSchema
from shieldon.storage.sql.sql_settings_repository import SqlSettingsRepository

NOW = 1_764_590_400
TABLES = [
    "shieldon_rules",
    "shieldon_logs",
    "shieldon_settings",
    "shieldon_counters",
    "shieldon_pool_members",
    "shieldon_edge_syncs",
    "shieldon_edge_entries",
    "shieldon_components",
    "shieldon_panel_users",
    "shieldon_panel_sessions",
    "shieldon_panel_limits",
    "shieldon_panel_files",
    "shieldon_panel_audit",
]


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock(NOW)


def sqlite_config(path: Path, **sections: object) -> ShieldonConfig:
    return ShieldonConfig.from_mapping({"database": {"path": str(path)}, **sections}, env={})


def test_keeps_everything_in_memory(clock: FrozenClock) -> None:
    with build(ShieldonConfig(), clock=clock) as setup:
        assert setup.database is None
        assert isinstance(setup.rules, InMemoryRuleRepository)
        assert isinstance(setup.logs, InMemoryLogRepository)
        assert isinstance(setup.settings, InMemorySettingsRepository)
        assert isinstance(setup.edge_state, InMemoryEdgeStateRepository)
        assert isinstance(setup.components, InMemoryComponentRepository)
        assert isinstance(setup.counters, InMemoryCounterStore)
        assert isinstance(setup.accounts, InMemoryAccountStore)
        assert isinstance(setup.sessions, InMemorySessionStore)
        assert isinstance(setup.limits, InMemoryLimitStore)
        assert isinstance(setup.two_factor_policy, InMemoryTwoFactorPolicyStore)
        assert setup.clock is clock
        assert setup.panel is None
        assert setup.migrate() == []


def test_shares_nothing_between_two_setups() -> None:
    first, second = build(ShieldonConfig()), build(ShieldonConfig())

    first.rules.save(Rule.deny("192.0.2.1", Reason.MANUAL_BAN, first.clock.now()))

    assert second.rules.find("192.0.2.1") is None


def test_keeps_everything_in_a_sqlite_file_readable_by_its_owner_only(
    tmp_path: Path, clock: FrozenClock
) -> None:
    path = tmp_path / "shieldon.sqlite"
    setup = build(sqlite_config(path), clock=clock)

    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert setup.database is not None
    assert setup.database.dialect is Dialect.SQLITE
    assert isinstance(setup.rules, SqlRuleRepository)
    assert isinstance(setup.logs, SqlLogRepository)
    assert isinstance(setup.settings, SqlSettingsRepository)
    assert isinstance(setup.edge_state, SqlEdgeStateRepository)
    assert isinstance(setup.components, SqlComponentRepository)
    assert isinstance(setup.counters, SqlCounterStore)
    assert isinstance(setup.accounts, SqlAccountStore)
    assert isinstance(setup.sessions, SqlSessionStore)
    assert isinstance(setup.limits, SqlLimitStore)
    assert isinstance(setup.two_factor_policy, SqlTwoFactorPolicyStore)

    assert setup.migrate() == TABLES
    assert setup.migrate() == TABLES  # Idempotent.

    setup.rules.save(Rule.deny("192.0.2.1", Reason.MANUAL_BAN, clock.now()))
    setup.counters.increment("hits", 60)
    setup.sessions.write("key", PanelSession("token", NOW + 60), NOW)
    setup.close()

    with pytest.raises(sqlite3.ProgrammingError):
        setup.database.value("SELECT 1")

    with build(sqlite_config(path), clock=clock) as again:
        assert again.rules.find("192.0.2.1") is not None
        assert again.counters.get("hits") == 1
        assert again.sessions.read("key", NOW) == PanelSession("token", NOW + 60)


def test_creates_the_tables_with_the_prefix(tmp_path: Path) -> None:
    config = ShieldonConfig.from_env(
        {"SHIELDON_DB_PATH": str(tmp_path / "x.sqlite"), "SHIELDON_DB_PREFIX": "app_"}
    )

    with build(config) as setup:
        assert setup.migrate() == [table.replace("shieldon_", "app_") for table in TABLES]


def test_opens_sqlite_in_memory() -> None:
    with build(sqlite_config(Path(":memory:"))) as setup:
        assert setup.migrate() == TABLES
        assert setup.counters.increment("hits", 60) == 1


def test_says_when_the_sqlite_file_cannot_be_made(tmp_path: Path) -> None:
    path = tmp_path / "missing" / "x.sqlite"

    with pytest.raises(ConfigError) as raised:
        build(sqlite_config(path))

    assert raised.value.key == "database.path"
    assert str(raised.value) == (f"database.path: Cannot create {path}: No such file or directory")


def test_says_when_the_sqlite_file_cannot_be_opened(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(path: str, **options: object) -> sqlite3.Connection:
        raise sqlite3.OperationalError("unable to open database file")

    monkeypatch.setattr(sqlite3, "connect", refuse)

    with pytest.raises(ConfigError, match=r"^database\.path: Cannot open .*unable to open"):
        build(sqlite_config(tmp_path / "x.sqlite"))


def test_runs_on_the_applications_sqlite_connection_and_leaves_it_open() -> None:
    connection = sqlite3.connect(":memory:")
    config = ShieldonConfig(database=DatabaseConfig(driver="sqlite", connection=connection))

    with build(config) as setup:
        setup.migrate()
        setup.accounts.insert(_new_account(), NOW)

    assert connection.execute("SELECT username FROM shieldon_panel_users").fetchall() == [("ada",)]
    connection.close()


def test_calls_a_connection_factory_once() -> None:
    opened: list[ScriptedConnection] = []

    def connect() -> ScriptedConnection:
        opened.append(ScriptedConnection())
        return opened[-1]

    config = ShieldonConfig.from_env(
        {"SHIELDON_DB_DRIVER": "pgsql"}, {"database.connection": connect}
    )
    setup = build(config)

    assert setup.database is not None
    assert len(opened) == 1
    assert setup.database.connection is opened[0]


def test_says_when_a_connection_factory_returns_no_connection() -> None:
    config = ShieldonConfig.from_env(
        {"SHIELDON_DB_DRIVER": "mysql"}, {"database.connection": lambda: 42}
    )

    with pytest.raises(ConfigError) as raised:
        build(config)

    assert raised.value.key == "database.connection"
    assert str(raised.value) == (
        "database.connection: the function returned int, not a DB-API 2.0 connection."
    )


@pytest.mark.parametrize(
    ("driver", "dialect"), [("mysql", Dialect.MY_SQL), ("pgsql", Dialect.POSTGRE_SQL)]
)
def test_runs_on_the_applications_connection_in_the_drivers_dialect(
    driver: str, dialect: Dialect
) -> None:
    connection = ScriptedConnection()
    config = ShieldonConfig.from_json(
        f'{{"database": {{"driver": "{driver}", "prefix": "app_"}}}}',
        env={},
        objects={"database.connection": connection},
    )
    setup = build(config)

    assert setup.database is not None
    assert setup.database.dialect is dialect
    assert isinstance(setup.counters, SqlCounterStore)
    assert isinstance(setup.sessions, SqlSessionStore)
    assert setup.migrate() == [table.replace("shieldon_", "app_") for table in TABLES]

    created = " ".join(sql for sql, _ in connection.executed)
    quoted = "`app_panel_users`" if dialect is Dialect.MY_SQL else '"app_panel_users"'
    assert f"CREATE TABLE IF NOT EXISTS {quoted}" in created

    setup.close()
    assert connection.rollbacks == 0  # The application's connection is left alone.


def test_refuses_a_connection_of_another_driver() -> None:
    connection = sqlite3.connect(":memory:")
    config = ShieldonConfig(database=DatabaseConfig(driver="mysql", connection=connection))

    with pytest.raises(ConfigError) as raised:
        build(config)

    assert raised.value.key == "database.connection"
    assert str(raised.value) == (
        "database.connection is a sqlite connection, but database.driver is mysql."
    )
    connection.close()


def test_refuses_a_connection_in_autocommit_mode() -> None:
    connection = sqlite3.connect(":memory:", isolation_level=None)
    config = ShieldonConfig(database=DatabaseConfig(driver="sqlite", connection=connection))

    with pytest.raises(ConfigError, match=r"^database\.connection: The connection must not be in"):
        build(config)

    connection.close()


def test_keeps_the_counters_and_the_sessions_in_a_cache(tmp_path: Path) -> None:
    counters, sessions = ArrayCache(), ArrayCache()
    config = ShieldonConfig.from_mapping(
        {
            "database": {"path": str(tmp_path / "x.sqlite")},
            "counters": {"driver": "cache", "cache": counters},
            "panel": {"sessions": {"driver": "cache", "cache": sessions}},
        },
        env={},
    )

    with build(config) as setup:
        assert isinstance(setup.counters, CacheCounterStore)
        assert isinstance(setup.sessions, CacheSessionStore)
        assert isinstance(setup.rules, SqlRuleRepository)

        setup.counters.increment("hits", 60)
        setup.sessions.write("key", PanelSession("token", NOW + 60), NOW)

    assert len(counters.values) == 1
    assert len(sessions.values) == 1


def test_keeps_the_counters_and_the_sessions_in_memory_beside_a_database(tmp_path: Path) -> None:
    config = ShieldonConfig(
        database=DatabaseConfig(path=str(tmp_path / "x.sqlite")),
        counters=CountersConfig(driver="memory"),
        panel=PanelConfig(sessions=SessionsConfig(driver="memory")),
    )

    with build(config) as setup:
        assert isinstance(setup.counters, InMemoryCounterStore)
        assert isinstance(setup.sessions, InMemorySessionStore)
        assert isinstance(setup.accounts, SqlAccountStore)


def test_builds_the_panels_options_from_the_configuration(
    tmp_path: Path, clock: FrozenClock
) -> None:
    visitors, audit = VisitorFactory(trusted_proxies=["10.0.0.0/8"]), RecordingAudit()
    config = sqlite_config(
        tmp_path / "x.sqlite",
        panel={
            "secret_key": SECRET_KEY,
            "path": "/admin",
            "session_minutes": 10,
            "secure_cookie": False,
            "cookie_name": "admin",
            "app_name": "Site",
            "locale": "ja",
            "logo_url": "/logo.png",
        },
    )

    routes = StaticAppRoutes(["/about"])

    with build(
        config, clock=clock, visitors=visitors, audit=audit, hasher=FAST_HASHER, routes=routes
    ) as setup:
        options = setup.panel_options()

        assert options is setup.panel
        assert (options.secret_key, options.path, options.session_minutes) == (
            SECRET_KEY,
            "/admin",
            10,
        )
        assert (options.secure_cookie, options.cookie_name, options.app_name) == (
            False,
            "admin",
            "Site",
        )
        assert (options.locale, options.logo_url) == (PanelLocale.JAPANESE, "/logo.png")
        assert options.accounts is setup.accounts
        assert options.sessions is setup.sessions
        assert options.limits is setup.limits
        assert options.two_factor_policy is setup.two_factor_policy
        assert options.components is setup.components
        assert options.routes is routes
        assert (options.visitors, options.audit, options.hasher, options.clock) == (
            visitors,
            audit,
            FAST_HASHER,
            clock,
        )
        assert isinstance(setup.asgi_panel(), AsgiPanel)
        assert isinstance(setup.wsgi_panel(), WsgiPanel)


def test_serves_the_panel_from_the_configuration(tmp_path: Path) -> None:
    config = sqlite_config(
        tmp_path / "x.sqlite", panel={"secret_key": SECRET_KEY, "secure_cookie": False}
    )

    with build(config) as setup:
        setup.migrate()
        answers: list[str] = []
        body = setup.wsgi_panel()(
            {"REQUEST_METHOD": "GET", "PATH_INFO": "/shieldon/login", "wsgi.input": None},
            lambda status, headers: answers.append(status),  # type: ignore[arg-type]
        )

        assert answers == ["200 OK"]
        assert b"/shieldon/static/assets/" in b"".join(body)
        assert setup.database is not None
        assert setup.database.value("SELECT COUNT(*) FROM shieldon_panel_sessions") == 1


def test_serves_no_panel_without_a_secret_key() -> None:
    setup = build(ShieldonConfig())

    for serve in (setup.panel_options, setup.asgi_panel, setup.wsgi_panel):
        with pytest.raises(ConfigError) as raised:
            serve()

        assert raised.value.key == "panel.secret_key"
        assert str(raised.value) == (
            "panel.secret_key is required to serve the panel: 32 characters or more, kept "
            "secret (SHIELDON_PANEL_SECRET_KEY)."
        )


def test_builds_the_firewalls_pieces_on_its_stores(clock: FrozenClock) -> None:
    setup = build(ShieldonConfig(), clock=clock)
    pipeline = InspectionPipeline([setup.rule_list_rule()])
    firewall = setup.firewall(pipeline)

    assert isinstance(firewall, Firewall)

    setup.rules.save(Rule.deny("192.0.2.1", Reason.MANUAL_BAN, clock.now()))

    assert firewall.inspect(Visitor("192.0.2.1")).action is Action.DENY
    assert firewall.inspect(Visitor("192.0.2.2")).action is Action.ALLOW
    assert setup.temporary_bans(60) is not setup.temporary_bans(60)
    assert setup.temporary_bans() is not None
    assert setup.requested_bans() is not None
    assert setup.resolve_challenge(pipeline) is not None
    assert setup.prune_expired()(30).rules == 0


def _new_account() -> NewAccount:
    return NewAccount(
        username="ada",
        name="Ada",
        password=FAST_HASHER.hash("a long enough password"),
        role=Role.OWNER,
        permissions=Role.OWNER.grant(None),
    )


# SQLite always, MySQL and PostgreSQL when a server is configured.
@pytest.fixture(params=configured())
def server(request: pytest.FixtureRequest) -> Iterator[tuple[str, SqlConnection]]:
    connection = open_connection(request.param)
    assert connection is not None
    yield request.param, connection
    close = getattr(connection, "close", None)
    if callable(close):
        close()


def test_keeps_everything_on_the_applications_connection(server: tuple[str, SqlConnection]) -> None:
    driver, connection = server
    config = ShieldonConfig.from_mapping(
        {
            "database": {"driver": driver, "connection": connection, "prefix": random_prefix()},
            "panel": {"secret_key": SECRET_KEY},
        },
        env={},
    )
    setup: Setup = build(config, hasher=FAST_HASHER)
    db = setup.database
    assert db is not None

    try:
        setup.migrate()
        setup.migrate()  # Idempotent, MySQL's indexes included.
        account_id = setup.accounts.insert(_new_account(), NOW)
        setup.sessions.write("key", PanelSession("token", NOW + 60), NOW)
        setup.rules.save(Rule.deny("192.0.2.1", Reason.MANUAL_BAN, setup.clock.now()))

        assert setup.accounts.find(account_id) is not None
        assert setup.sessions.read("key", NOW) == PanelSession("token", NOW + 60)
        assert setup.counters.increment("hits", 60) == 1
        assert setup.rules.find("192.0.2.1") is not None
    finally:
        PanelSchema(db).drop()
        SqlSchema(db).drop()


def test_runs_the_stages_it_is_given_as_the_panel_arranges_them(clock: FrozenClock) -> None:
    setup = build(ShieldonConfig(), clock=clock, stages=["rule_list"])
    firewall = setup.firewall()

    setup.rules.save(Rule.deny("192.0.2.1", Reason.MANUAL_BAN, clock.now()))

    assert firewall.inspect(Visitor("192.0.2.1")).action is Action.DENY
    assert setup.pipeline.current().stages() == ["rule_list"]
    assert setup.resolve_challenge() is not None
    # The setup's own pipeline given back is no pipeline built in code.
    setup.firewall(setup.pipeline)
    assert not setup.pipeline.bypassed


def test_says_which_stage_does_not_fit() -> None:
    with pytest.raises(ConfigError) as raised:
        build(ShieldonConfig(), stages=["geo"])

    assert raised.value.key == "stages"
    assert str(raised.value).startswith('stages: "geo" is not one of Shieldon\'s own stages')
