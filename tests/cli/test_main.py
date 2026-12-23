"""The ``shieldon`` command on the configuration: --config, the environment, migrate and run()."""

import io
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from tests.fakes.panels import FAST_HASHER
from tests.fakes.scripted_connection import ScriptedConnection

from shieldon.cli.admin import Console
from shieldon.cli.main import main, run
from shieldon.config import DatabaseConfig, ShieldonConfig, build
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.logs.log_entry import LogEntry

PASSWORD = "a long enough password"  # noqa: S105 -- a sample


class Streams:
    def __init__(self, stdin: str = "") -> None:
        self.stdout = io.StringIO()
        self.stderr = io.StringIO()
        self.console = Console(io.StringIO(stdin), self.stdout, self.stderr, input, False)


def tables(path: Path) -> list[str]:
    connection = sqlite3.connect(path)
    try:
        rows = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' "
            "ORDER BY name"
        )
        return [str(name) for (name,) in rows]
    finally:
        connection.close()


def write_config(tmp_path: Path, database: str) -> Path:
    path = tmp_path / "shieldon.json"
    path.write_text(database)
    return path


def test_migrates_the_database_of_a_configuration_file(tmp_path: Path) -> None:
    database = tmp_path / "shieldon.sqlite"
    config = write_config(
        tmp_path, f'{{"database": {{"driver": "sqlite", "path": "{database}", "prefix": "app_"}}}}'
    )
    streams = Streams()

    assert main(["migrate", "--config", str(config)], console=streams.console, env={}) == 0
    assert streams.stdout.getvalue() == (
        "The tables are ready (sqlite): app_rules, app_logs, app_settings, app_counters, "
        "app_pool_members, app_edge_syncs, app_edge_entries, app_components, "
        "app_panel_users, app_panel_sessions, app_panel_limits, app_panel_files, "
        "app_panel_audit.\n"
    )
    assert len(tables(database)) == 13
    assert all(name.startswith("app_") for name in tables(database))
    # Again, with nothing left to create.
    assert main(["migrate", "--config", str(config)], console=Streams().console, env={}) == 0


def test_migrates_the_database_of_the_environment(tmp_path: Path) -> None:
    database = tmp_path / "shieldon.sqlite"
    env = {"SHIELDON_DB_DRIVER": "sqlite", "SHIELDON_DB_PATH": str(database)}

    assert main(["migrate"], console=Streams().console, env=env) == 0
    assert "shieldon_panel_users" in tables(database)


def test_creates_an_account_in_the_database_of_a_configuration_file(tmp_path: Path) -> None:
    database = tmp_path / "shieldon.sqlite"
    config = write_config(tmp_path, f'{{"database": {{"path": "{database}"}}}}')
    streams = Streams(PASSWORD + "\n")
    argv = ["admin", "create", "ada", "--password-stdin", "--config", str(config)]

    assert main(argv, console=streams.console, hasher=FAST_HASHER, env={}) == 0

    listing = Streams()
    assert main(["admin", "list", "--config", str(config)], console=listing.console, env={}) == 0
    assert listing.stdout.getvalue().splitlines()[1].startswith("ada ")


def test_the_options_win_over_the_configuration_file(tmp_path: Path) -> None:
    database = tmp_path / "shieldon.sqlite"
    config = write_config(tmp_path, f'{{"database": {{"path": "{database}"}}}}')

    assert (
        main(
            ["migrate", "--config", str(config), "--prefix", "x_"],
            console=Streams().console,
            env={"SHIELDON_DB_PREFIX": "env_"},
        )
        == 0
    )
    assert "x_rules" in tables(database)


def test_the_database_option_wins_over_the_environment(tmp_path: Path) -> None:
    database = tmp_path / "chosen.sqlite"
    env = {"SHIELDON_DB_PATH": str(tmp_path / "other.sqlite"), "SHIELDON_DB_PREFIX": "env_"}

    assert main(["migrate", "--database", str(database)], console=Streams().console, env=env) == 0
    assert "env_rules" in tables(database)
    assert not (tmp_path / "other.sqlite").exists()


@pytest.mark.parametrize(
    "env",
    [
        pytest.param({"SHIELDON_DB_DRIVER": "mysql"}, id="a driver that needs a connection"),
        pytest.param({"SHIELDON_DB_PREFIX": "bad-prefix"}, id="a prefix the option replaces"),
        pytest.param(
            {"SHIELDON_DB_DRIVER": "sqlite", "SHIELDON_DB_PATH": "other.sqlite"},
            id="another file",
        ),
    ],
)
def test_the_options_replace_an_environment_that_could_not_be_built(
    tmp_path: Path, env: dict[str, str]
) -> None:
    database = tmp_path / "chosen.sqlite"
    streams = Streams()
    argv = ["migrate", "--database", str(database), "--prefix", "ok_"]

    assert main(argv, console=streams.console, env=env) == 0, streams.stderr.getvalue()
    assert "ok_rules" in tables(database)

    listing = Streams()
    argv = ["admin", "list", "--database", str(database), "--prefix", "ok_"]
    assert main(argv, console=listing.console, env=env) == 0, listing.stderr.getvalue()


def test_the_prefix_option_replaces_a_refused_prefix_of_the_file(tmp_path: Path) -> None:
    database = tmp_path / "shieldon.sqlite"
    config = write_config(
        tmp_path, f'{{"database": {{"path": "{database}", "prefix": "bad-prefix"}}}}'
    )
    argv = ["migrate", "--config", str(config), "--prefix", "ok_"]

    assert main(argv, console=Streams().console, env={}) == 0
    assert "ok_rules" in tables(database)


@pytest.mark.parametrize(
    "env",
    [
        {"SHIELDON_COUNTERS_DRIVER": "cache"},
        {"SHIELDON_PANEL_SESSIONS_DRIVER": "cache"},
        {"SHIELDON_COUNTERS_DRIVER": "redis", "SHIELDON_PANEL_SESSIONS_DRIVER": "nope"},
    ],
)
def test_ignores_the_counters_and_the_sessions_it_never_uses(
    tmp_path: Path, env: dict[str, str]
) -> None:
    database = tmp_path / "shieldon.sqlite"
    env = {**env, "SHIELDON_DB_PATH": str(database)}
    config = write_config(
        tmp_path, '{"counters": {"driver": "cache"}, "panel": {"sessions": {"driver": "cache"}}}'
    )

    assert main(["migrate"], console=Streams().console, env=env) == 0
    assert main(["admin", "list", "--config", str(config)], console=Streams().console, env=env) == 0


def test_names_the_key_of_a_file_section_that_is_no_mapping(tmp_path: Path) -> None:
    config = write_config(tmp_path, '{"database": "x.sqlite", "panel": 1}')
    streams = Streams()

    assert (
        main(
            ["migrate", "--config", str(config), "--prefix", "x_"], console=streams.console, env={}
        )
        == 1
    )
    assert streams.stderr.getvalue() == "error: database must be a mapping of keys to values.\n"


def test_says_the_old_variable_is_no_longer_read() -> None:
    streams = Streams()

    assert (
        main(["admin", "list"], console=streams.console, env={"SHIELDON_DATABASE": "a.sqlite"}) == 2
    )
    assert streams.stderr.getvalue().endswith(
        "SHIELDON_DATABASE is no longer read: set SHIELDON_DB_PATH (and "
        "SHIELDON_DB_DRIVER=sqlite) in its place.\n"
    )


def test_takes_a_configuration_file_or_a_database_not_both(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exited:
        main(["migrate", "--config", "a.json", "--database", "b.sqlite"], env={})

    assert exited.value.code == 2
    assert "not allowed with argument" in capsys.readouterr().err


def test_says_what_is_wrong_in_the_configuration_file(tmp_path: Path) -> None:
    config = write_config(tmp_path, '{"database": {"driver": "sqlite"}}')
    streams = Streams()

    assert main(["migrate", "--config", str(config)], console=streams.console, env={}) == 1
    assert streams.stderr.getvalue() == (
        "error: database.path is required for driver sqlite (or give database.connection).\n"
    )


def test_says_how_to_run_it_on_a_connection_of_the_applications(tmp_path: Path) -> None:
    config = write_config(tmp_path, '{"database": {"driver": "mysql"}}')
    streams = Streams()

    assert main(["admin", "list", "--config", str(config)], console=streams.console, env={}) == 1
    assert streams.stderr.getvalue() == (
        "error: database.connection is required for driver mysql: the application opens it "
        "with its driver. The shieldon command cannot open one: run it from a script of your "
        "own with shieldon.cli.main.run(argv, config), the config holding your connection "
        "(see PANEL.md).\n"
    )


def test_runs_on_the_applications_connection() -> None:
    connection = ScriptedConnection()
    config = ShieldonConfig(database=DatabaseConfig(driver="pgsql", connection=connection))
    streams = Streams()

    assert run(["migrate"], config, console=streams.console) == 0
    assert streams.stdout.getvalue().startswith("The tables are ready (pgsql): shieldon_rules,")
    assert any('"shieldon_panel_users"' in sql for sql, _ in connection.executed)

    listing = Streams()
    assert run(["admin", "list"], config, console=listing.console) == 0
    assert "No accounts yet" in listing.stdout.getvalue()


def test_runs_on_a_sqlite_connection_of_the_applications() -> None:
    connection = sqlite3.connect(":memory:")
    config = ShieldonConfig(database=DatabaseConfig(driver="sqlite", connection=connection))
    streams = Streams(PASSWORD + "\n")

    argv = ["admin", "create", "ada", "--password-stdin"]
    assert run(argv, config, console=streams.console, hasher=FAST_HASHER) == 0
    assert connection.execute("SELECT username FROM shieldon_panel_users").fetchall() == [("ada",)]
    connection.close()


def test_runs_in_memory_with_nothing_to_migrate() -> None:
    streams = Streams()

    assert run(["migrate"], ShieldonConfig(), console=streams.console) == 0
    assert streams.stdout.getvalue() == (
        "The memory driver keeps everything in the process: no table to create.\n"
    )


@pytest.mark.parametrize("task", [["list"], ["create", "ada", "--password-stdin"]])
def test_run_refuses_the_accounts_of_the_memory_driver(task: list[str]) -> None:
    streams = Streams(PASSWORD + "\n")
    config = ShieldonConfig.from_mapping({}, env={})

    assert run(["admin", *task], config, console=streams.console, hasher=FAST_HASHER) == 2
    assert streams.stdout.getvalue() == ""
    assert streams.stderr.getvalue() == (
        "error: The database driver is memory, which keeps nothing: an account would be gone "
        "when the process exits. Configure database.driver sqlite, mysql or pgsql.\n"
    )


def test_says_when_the_connection_cannot_be_used() -> None:
    connection = sqlite3.connect(":memory:")
    config = ShieldonConfig(database=DatabaseConfig(driver="mysql", connection=connection))
    streams = Streams()

    assert run(["migrate"], config, console=streams.console) == 1
    assert streams.stderr.getvalue() == (
        "error: database.connection is a sqlite connection, but database.driver is mysql.\n"
    )
    connection.close()


def test_uses_the_terminal_by_default(capsys: pytest.CaptureFixture[str]) -> None:
    assert run(["migrate"], ShieldonConfig()) == 0
    assert "no table to create" in capsys.readouterr().out


# The scheduled jobs: prune and edge-sync, on the settings the panel stored.


def test_prune_deletes_the_logs_older_than_the_stored_retention(tmp_path: Path) -> None:
    database = str(tmp_path / "shieldon.sqlite")
    setup = build(ShieldonConfig(database=DatabaseConfig(path=database)))
    setup.migrate()
    setup.settings.put({"logs.retention_days": 1})

    for days in (0, 2):
        setup.logs.append(
            LogEntry(
                ip="192.0.2.1",
                action=Action.DENY,
                reason=Reason.MANUAL_BAN,
                occurred_at=datetime.now(UTC) - timedelta(days=days, minutes=1),
                detail=None,
                method="GET",
                path="/",
                user_agent="",
                id=None,
            )
        )
    setup.close()
    streams = Streams()

    assert main(["prune", "--database", database], console=streams.console, env={}) == 0
    assert streams.stdout.getvalue() == "Deleted 0 expired rules and 1 old log entries.\n"


def test_edge_sync_says_when_no_edge_firewall_is_switched_on(tmp_path: Path) -> None:
    database = str(tmp_path / "shieldon.sqlite")
    streams = Streams()

    assert main(["edge-sync", "--database", database], console=streams.console, env={}) == 1
    assert "does not exist" in streams.stderr.getvalue()

    assert main(["migrate", "--database", database], console=streams.console, env={}) == 0
    streams = Streams()

    assert main(["edge-sync", "--database", database], console=streams.console, env={}) == 0
    assert streams.stdout.getvalue().startswith("No edge firewall is switched on")


def test_edge_sync_runs_dry_and_fails_when_a_provider_fails() -> None:
    config = ShieldonConfig(database=DatabaseConfig(driver="sqlite", path=":memory:"))
    drivers = {"edge": {"drivers": ["cloudflare"]}}
    streams = Streams()

    status = run(
        ["edge-sync", "--dry-run"], config, console=streams.console, static_settings=drivers
    )

    assert status == 1
    assert streams.stdout.getvalue().startswith("Dry run: nothing is changed.\nFAIL cloudflare")
