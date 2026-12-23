"""ShieldonConfig: the keys, their defaults, the environment and the errors that name the key."""

from pathlib import Path

import pytest
from tests.fakes.array_cache import ArrayCache
from tests.fakes.scripted_connection import ScriptedConnection

from shieldon.config import (
    ConfigError,
    CountersConfig,
    DatabaseConfig,
    PanelConfig,
    SessionsConfig,
    ShieldonConfig,
)
from shieldon.config.shieldon_config import ENVIRONMENT
from shieldon.enums.database_driver import DatabaseDriver
from shieldon.enums.panel_locale import PanelLocale
from shieldon.enums.store_driver import StoreDriver

KEY = "k" * 40


def test_keeps_everything_in_memory_by_default() -> None:
    config = ShieldonConfig.from_mapping({}, env={})

    assert config == ShieldonConfig()
    assert config.database.kind is DatabaseDriver.MEMORY
    assert config.database.prefix == "shieldon_"
    assert config.counters.kind is StoreDriver.MEMORY
    assert config.panel.sessions.kind is StoreDriver.MEMORY
    assert config.panel.secret_key is None
    assert config.panel.path == "/shieldon"


def test_reads_every_key() -> None:
    cache = ArrayCache()
    config = ShieldonConfig.from_mapping(
        {
            "database": {"driver": "sqlite", "path": "/var/lib/app/shieldon.sqlite", "prefix": ""},
            "counters": {"driver": "cache", "cache": cache},
            "panel": {
                "path": "/admin/shieldon",
                "secret_key": KEY,
                "session_minutes": 45,
                "secure_cookie": False,
                "cookie_name": "panel",
                "app_name": "My site",
                "locale": "zh_TW",
                "logo_url": "/logo.svg",
                "sessions": {"driver": "memory"},
            },
        },
        env={},
    )

    assert config.database == DatabaseConfig(
        driver="sqlite", path="/var/lib/app/shieldon.sqlite", prefix=""
    )
    assert config.counters.cache is cache
    assert config.counters.kind is StoreDriver.CACHE
    assert config.panel.sessions.kind is StoreDriver.MEMORY
    assert config.panel == PanelConfig(
        secret_key=KEY,
        path="/admin/shieldon",
        session_minutes=45,
        secure_cookie=False,
        cookie_name="panel",
        app_name="My site",
        locale=PanelLocale.TRADITIONAL_CHINESE,
        logo_url="/logo.svg",
        sessions=SessionsConfig(driver="memory"),
    )


def test_keeps_the_stores_in_the_database_unless_it_is_memory(tmp_path: Path) -> None:
    config = ShieldonConfig(database=DatabaseConfig(path=tmp_path / "x.sqlite"))  # type: ignore[arg-type]

    assert config.database.kind is DatabaseDriver.SQLITE
    assert config.counters.kind is StoreDriver.DATABASE
    assert config.panel.sessions.kind is StoreDriver.DATABASE


def test_takes_a_path_object_from_a_mapping(tmp_path: Path) -> None:
    config = ShieldonConfig.from_mapping({"database": {"path": tmp_path / "x.sqlite"}}, env={})

    assert config.database.path == str(tmp_path / "x.sqlite")


def test_reads_the_environment_variables() -> None:
    env = {
        "SHIELDON_DB_DRIVER": "sqlite",
        "SHIELDON_DB_PATH": "/data/shieldon.sqlite",
        "SHIELDON_DB_PREFIX": "app_",
        "SHIELDON_COUNTERS_DRIVER": "memory",
        "SHIELDON_PANEL_SESSIONS_DRIVER": "database",
        "SHIELDON_PANEL_PATH": "/guard",
        "SHIELDON_PANEL_SECRET_KEY": KEY,
        "SHIELDON_PANEL_SESSION_MINUTES": "15",
    }
    config = ShieldonConfig.from_env(env)

    assert set(ENVIRONMENT.values()) == set(env)
    assert config.database == DatabaseConfig(
        driver="sqlite", path="/data/shieldon.sqlite", prefix="app_"
    )
    assert config.counters.kind is StoreDriver.MEMORY
    assert config.panel.sessions.kind is StoreDriver.DATABASE
    assert (config.panel.path, config.panel.secret_key, config.panel.session_minutes) == (
        "/guard",
        KEY,
        15,
    )


def test_the_configuration_wins_over_the_environment_and_the_environment_over_the_defaults() -> (
    None
):
    env = {"SHIELDON_DB_PATH": "/from/env.sqlite", "SHIELDON_DB_PREFIX": "env_", "X": "y"}
    config = ShieldonConfig.from_mapping({"database": {"path": "/from/config.sqlite"}}, env=env)

    assert config.database.path == "/from/config.sqlite"
    assert config.database.prefix == "env_"
    assert config.panel.session_minutes == 30


def test_takes_an_empty_variable_as_unset() -> None:
    config = ShieldonConfig.from_env({"SHIELDON_DB_DRIVER": "", "SHIELDON_PANEL_PATH": ""})

    assert config == ShieldonConfig()


def test_reads_the_process_environment_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    for variable in ENVIRONMENT.values():
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setenv("SHIELDON_PANEL_PATH", "/from-process")

    assert ShieldonConfig.from_mapping({}).panel.path == "/from-process"
    assert ShieldonConfig.from_env().panel.path == "/from-process"


def test_reads_json_with_the_applications_objects() -> None:
    connection = ScriptedConnection()
    cache = ArrayCache()
    config = ShieldonConfig.from_json(
        '{"database": {"driver": "mysql"}, "panel": {"sessions": {"driver": "cache"}}}',
        env={},
        objects={"database.connection": connection, "panel.sessions.cache": cache},
    )

    assert config.database.kind is DatabaseDriver.MY_SQL
    assert config.database.connection is connection
    assert config.panel.sessions.cache is cache
    assert config.counters.kind is StoreDriver.DATABASE


def test_reads_a_file(tmp_path: Path) -> None:
    path = tmp_path / "shieldon.json"
    path.write_text('{"database": {"driver": "sqlite", "path": "a.sqlite"}}')

    assert ShieldonConfig.from_file(path, env={}).database.path == "a.sqlite"
    assert ShieldonConfig.from_file(str(path), env={}).database.path == "a.sqlite"


def test_takes_a_connection_factory() -> None:
    def connect() -> ScriptedConnection:
        return ScriptedConnection()

    config = ShieldonConfig.from_env(
        {"SHIELDON_DB_DRIVER": "pgsql"}, {"database.connection": connect}
    )

    assert config.database.kind is DatabaseDriver.POSTGRE_SQL
    assert config.database.connection is connect


@pytest.mark.parametrize(
    ("make", "key", "message"),
    [
        pytest.param(
            lambda: ShieldonConfig.from_mapping({"databse": {}}, env={}),
            "databse",
            "databse is not a configuration key; the top level takes counters, database, panel.",
            id="unknown top-level key",
        ),
        pytest.param(
            lambda: ShieldonConfig.from_mapping({"database": {"host": "x"}}, env={}),
            "database.host",
            "database.host is not a configuration key; database takes connection, driver, "
            "path, prefix.",
            id="unknown key",
        ),
        pytest.param(
            lambda: ShieldonConfig.from_mapping({"panel": {"sessions": "database"}}, env={}),
            "panel.sessions",
            "panel.sessions must be a mapping of keys to values.",
            id="section not a mapping",
        ),
        pytest.param(
            lambda: ShieldonConfig.from_mapping({"database": {"driver": "oracle"}}, env={}),
            "database.driver",
            'database.driver must be one of memory, sqlite, mysql, pgsql; "oracle" given.',
            id="unknown database driver",
        ),
        pytest.param(
            lambda: ShieldonConfig.from_mapping({"database": {"driver": "mysql"}}, env={}),
            "database.connection",
            "database.connection is required for driver mysql: the application opens it "
            "with its driver.",
            id="mysql without a connection",
        ),
        pytest.param(
            lambda: ShieldonConfig.from_mapping({"database": {"driver": "pgsql"}}, env={}),
            "database.connection",
            "database.connection is required for driver pgsql: the application opens it "
            "with its driver.",
            id="pgsql without a connection",
        ),
        pytest.param(
            lambda: DatabaseConfig(driver="pgsql", path="x", connection=ScriptedConnection()),
            "database.path",
            "database.path is only for driver sqlite, not pgsql.",
            id="pgsql with a path",
        ),
        pytest.param(
            lambda: DatabaseConfig(driver="sqlite"),
            "database.path",
            "database.path is required for driver sqlite (or give database.connection).",
            id="sqlite without a path",
        ),
        pytest.param(
            lambda: DatabaseConfig(driver="sqlite", path="x", connection=ScriptedConnection()),
            "database.path",
            "database.path and database.connection exclude each other: give one.",
            id="sqlite with both",
        ),
        pytest.param(
            lambda: DatabaseConfig(driver="memory", path="x"),
            "database.path",
            "database.path is not used by driver memory, which keeps everything in the process.",
            id="memory with a path",
        ),
        pytest.param(
            lambda: DatabaseConfig(driver="memory", connection=ScriptedConnection()),
            "database.connection",
            "database.connection is not used by driver memory, which keeps everything in the "
            "process.",
            id="memory with a connection",
        ),
        pytest.param(
            lambda: DatabaseConfig(connection=ScriptedConnection()),
            "database.driver",
            "database.driver is required with a database.connection: mysql, pgsql or sqlite.",
            id="connection without a driver",
        ),
        pytest.param(
            lambda: DatabaseConfig(path="x", prefix="no-dash"),
            "database.prefix",
            "database.prefix: The table prefix must be empty or up to 32 letters, digits and "
            'underscores not starting with a digit, "no-dash" given.',
            id="bad prefix",
        ),
        pytest.param(
            lambda: CountersConfig(driver="redis"),
            "counters.driver",
            'counters.driver must be one of database, cache, memory; "redis" given.',
            id="unknown counters driver",
        ),
        pytest.param(
            lambda: CountersConfig(driver="cache"),
            "counters.cache",
            "counters.cache is required for driver cache: a Cache of the application's.",
            id="cache counters without a cache",
        ),
        pytest.param(
            lambda: SessionsConfig(cache=ArrayCache()),
            "panel.sessions.cache",
            "panel.sessions.cache is only used by driver cache; set panel.sessions.driver to "
            '"cache".',
            id="a cache without the cache driver",
        ),
        pytest.param(
            lambda: PanelConfig(secret_key="short"),  # noqa: S106 -- a sample
            "panel.secret_key",
            "panel.secret_key: The panel's secret_key must have at least 32 characters; "
            'make one with: python -c "import secrets; print(secrets.token_urlsafe(48))"',
            id="short secret key",
        ),
        pytest.param(
            lambda: PanelConfig(path="/admin/"),
            "panel.path",
            'panel.path: The panel\'s path is "/" and one or more segments of letters, '
            'digits, ".", "_", "~" or "-", with no "/" at the end, "/admin/" given.',
            id="bad path",
        ),
        pytest.param(
            lambda: PanelConfig(cookie_name="a b"),
            "panel.cookie_name",
            'panel.cookie_name: "a b" is not a cookie name.',
            id="bad cookie name",
        ),
        pytest.param(
            lambda: PanelConfig(session_minutes=0),
            "panel.session_minutes",
            "panel.session_minutes: session_minutes must be 1 or more, 0 given.",
            id="no minutes",
        ),
        pytest.param(
            lambda: PanelConfig(locale="xx"),
            "panel.locale",
            "panel.locale must be one of en, zh_TW, zh_CN, ja, ko, fr, de, es, pt_BR, it, ru, "
            'tr, vi, id, ar; "xx" given.',
            id="unknown locale",
        ),
    ],
)
def test_names_the_key_at_fault(make: object, key: str, message: str) -> None:
    with pytest.raises(ConfigError) as raised:
        make()  # type: ignore[operator]

    assert raised.value.key == key
    assert str(raised.value) == message


@pytest.mark.parametrize(
    ("data", "key", "message"),
    [
        ({"database": {"path": 7}}, "database.path", "database.path must be a string."),
        (
            {"panel": {"session_minutes": "soon"}},
            "panel.session_minutes",
            "panel.session_minutes must be a whole number.",
        ),
        (
            {"panel": {"session_minutes": True}},
            "panel.session_minutes",
            "panel.session_minutes must be a whole number.",
        ),
        (
            {"panel": {"secure_cookie": "yes"}},
            "panel.secure_cookie",
            "panel.secure_cookie must be true or false.",
        ),
        (
            {"database": {"driver": "mysql", "connection": "mysql://localhost"}},
            "database.connection",
            "database.connection must be a DB-API 2.0 connection or a function that opens one.",
        ),
        (
            {"counters": {"driver": "cache", "cache": "redis://localhost"}},
            "counters.cache",
            "counters.cache must be a Cache: an object with get, set, delete and has.",
        ),
    ],
)
def test_names_the_key_of_a_value_of_the_wrong_type(
    data: dict[str, object], key: str, message: str
) -> None:
    with pytest.raises(ConfigError) as raised:
        ShieldonConfig.from_mapping(data, env={})

    assert (raised.value.key, str(raised.value)) == (key, message)


def test_names_the_variable_a_refused_value_came_from() -> None:
    with pytest.raises(ConfigError) as raised:
        ShieldonConfig.from_env({"SHIELDON_PANEL_SESSION_MINUTES": "0"})

    assert raised.value.key == "panel.session_minutes"
    assert str(raised.value) == (
        "panel.session_minutes: session_minutes must be 1 or more, 0 given. "
        "(from SHIELDON_PANEL_SESSION_MINUTES)"
    )


def test_asks_for_the_connection_of_a_driver_from_the_environment() -> None:
    with pytest.raises(ConfigError) as raised:
        ShieldonConfig.from_env({"SHIELDON_DB_DRIVER": "mysql"})

    # The connection is what is missing, and it never comes from the environment:
    # the error names the variable the driver came from.
    assert raised.value.key == "database.connection"
    assert str(raised.value) == (
        "database.connection is required for driver mysql: the application opens it with "
        "its driver. (database.driver from SHIELDON_DB_DRIVER)"
    )


@pytest.mark.parametrize(
    ("env", "key", "note"),
    [
        (
            {"SHIELDON_COUNTERS_DRIVER": "cache"},
            "counters.cache",
            "(counters.driver from SHIELDON_COUNTERS_DRIVER)",
        ),
        (
            {"SHIELDON_PANEL_SESSIONS_DRIVER": "cache"},
            "panel.sessions.cache",
            "(panel.sessions.driver from SHIELDON_PANEL_SESSIONS_DRIVER)",
        ),
        (
            {"SHIELDON_DB_DRIVER": "sqlite", "SHIELDON_DB_PREFIX": "bad-prefix"},
            "database.prefix",
            "(from SHIELDON_DB_PREFIX)",
        ),
    ],
)
def test_names_the_variable_of_the_driver_an_error_is_about(
    env: dict[str, str], key: str, note: str
) -> None:
    with pytest.raises(ConfigError) as raised:
        ShieldonConfig.from_mapping({"database": {"path": "x.sqlite"}}, env=env)

    assert raised.value.key == key
    assert str(raised.value).endswith(f" {note}")


def test_names_the_driver_variable_over_a_file_that_gives_only_a_prefix() -> None:
    with pytest.raises(ConfigError) as raised:
        ShieldonConfig.from_mapping(
            {"database": {"prefix": "app_"}}, env={"SHIELDON_DB_DRIVER": "pgsql"}
        )

    assert str(raised.value).endswith("(database.driver from SHIELDON_DB_DRIVER)")


def test_the_environment_never_describes_half_of_the_configurations_database() -> None:
    # A path in the configuration: a SQLite file, whatever the environment's driver.
    config = ShieldonConfig.from_mapping(
        {"database": {"path": "a.sqlite"}}, env={"SHIELDON_DB_DRIVER": "mysql"}
    )
    assert (config.database.kind, config.database.path) == (DatabaseDriver.SQLITE, "a.sqlite")

    # Another driver, or a connection, in the configuration: no path from the environment.
    env = {"SHIELDON_DB_PATH": "/env.sqlite", "SHIELDON_DB_PREFIX": "env_"}
    config = ShieldonConfig.from_mapping({"database": {"driver": "memory"}}, env=env)
    assert (config.database.kind, config.database.path) == (DatabaseDriver.MEMORY, None)
    assert config.database.prefix == "env_"

    connection = ScriptedConnection()
    config = ShieldonConfig.from_mapping(
        {"database": {"driver": "mysql", "connection": connection}}, env=env
    )
    assert (config.database.kind, config.database.path) == (DatabaseDriver.MY_SQL, None)

    # The configuration's sqlite with no path still takes the environment's.
    config = ShieldonConfig.from_mapping({"database": {"driver": "sqlite"}}, env=env)
    assert config.database.path == "/env.sqlite"

    # The environment's driver with the application's connection, as from_env(objects=...).
    config = ShieldonConfig.from_env(
        {"SHIELDON_DB_DRIVER": "pgsql"}, {"database.connection": connection}
    )
    assert config.database.kind is DatabaseDriver.POSTGRE_SQL


@pytest.mark.parametrize("value", ["redis://user:pw@host", "user:pw@host/db"])
def test_never_shows_a_connection_string_given_as_a_driver(value: str) -> None:
    with pytest.raises(ConfigError) as raised:
        ShieldonConfig.from_env({"SHIELDON_DB_DRIVER": value})

    assert "pw" not in str(raised.value)
    assert str(raised.value) == (
        "database.driver must be one of memory, sqlite, mysql, pgsql; a connection string "
        "given. (from SHIELDON_DB_DRIVER)"
    )


def test_resolves_every_sections_driver_the_same_way() -> None:
    config = ShieldonConfig(database=DatabaseConfig(path="a.sqlite"))

    assert config.database.driver is config.database.kind is DatabaseDriver.SQLITE
    assert config.counters.driver is config.counters.kind is StoreDriver.DATABASE
    assert config.panel.sessions.driver is config.panel.sessions.kind is StoreDriver.DATABASE
    # Outside a ShieldonConfig nothing says which database: the database driver.
    assert CountersConfig().driver is None
    assert CountersConfig().kind is StoreDriver.DATABASE
    assert SessionsConfig(driver="memory").kind is StoreDriver.MEMORY


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("{", "The configuration is not JSON: Expecting property name"),
        ("[]", "The configuration must be a JSON object."),
    ],
)
def test_refuses_json_that_is_not_an_object(text: str, message: str) -> None:
    with pytest.raises(ConfigError, match=f"^{message}"):
        ShieldonConfig.from_json(text, env={})


def test_refuses_an_object_under_another_key() -> None:
    with pytest.raises(ConfigError) as raised:
        ShieldonConfig.from_json("{}", env={}, objects={"database.path": "x"})

    assert raised.value.key == "database.path"
    assert str(raised.value) == (
        "objects takes database.connection, counters.cache, panel.sessions.cache; "
        "database.path given."
    )


def test_says_when_the_file_cannot_be_read(tmp_path: Path) -> None:
    path = tmp_path / "missing.json"

    with pytest.raises(ConfigError, match=f"^Cannot read the configuration {path}: No such file"):
        ShieldonConfig.from_file(path, env={})


def test_never_shows_the_secret_key_or_the_objects() -> None:
    config = ShieldonConfig(
        database=DatabaseConfig(driver="mysql", connection=ScriptedConnection()),
        panel=PanelConfig(secret_key=KEY),
    )

    assert KEY not in repr(config)
    assert "ScriptedConnection" not in repr(config)
