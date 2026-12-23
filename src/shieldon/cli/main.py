"""The ``shieldon`` command (``python -m shieldon``)."""

import argparse
import os
import sqlite3
from collections.abc import Mapping, Sequence

from shieldon import __version__
from shieldon.cli.admin import AdminCommand, Console
from shieldon.config.config_error import ConfigError
from shieldon.config.setup import build
from shieldon.config.shieldon_config import ShieldonConfig, read_file
from shieldon.enums.database_driver import DatabaseDriver
from shieldon.panel.accounts.accounts import Accounts
from shieldon.panel.auth.password_hasher import PasswordHasher

# What the stock command cannot do: open a connection of the application's.
_OWN_SCRIPT = (
    " The shieldon command cannot open one: run it from a script of your own with "
    "shieldon.cli.main.run(argv, config), the config holding your connection (see PANEL.md)."
)


def parser(*, storage_options: bool = True) -> argparse.ArgumentParser:
    """The command's arguments; without ``storage_options`` for ``run()``, which takes a config."""
    root = argparse.ArgumentParser(prog="shieldon", description="Shieldon, from the command line.")
    root.add_argument("--version", action="version", version=f"shieldon {__version__}")
    storage = argparse.ArgumentParser(add_help=False)

    if storage_options:
        source = storage.add_mutually_exclusive_group()
        source.add_argument(
            "--config",
            help=(
                "a JSON configuration file (ShieldonConfig.from_json()); the SHIELDON_* "
                "environment variables fill in the keys it leaves out"
            ),
        )
        source.add_argument("--database", help="a SQLite file: database.driver sqlite at this path")
        storage.add_argument("--prefix", help="the tables' prefix (database.prefix: shieldon_)")

    commands = root.add_subparsers(dest="command", required=True)
    admin = commands.add_parser(
        "admin",
        parents=[storage],
        help="the admin panel's accounts: create, password or list",
        description=(
            "The admin panel's accounts, in the configured database: create one (the only "
            "way to create the first Owner), set a password, or list them. Its tables are "
            "created when missing."
        ),
    )
    AdminCommand.configure(admin)
    commands.add_parser(
        "migrate",
        parents=[storage],
        help="create the tables the configured stores need",
        description=(
            "Create the tables of the configured database that do not exist yet: the "
            "firewall's and the admin panel's. Safe to run on every deploy."
        ),
    )

    return root


def main(
    argv: Sequence[str] | None = None,
    *,
    console: Console | None = None,
    hasher: PasswordHasher | None = None,
    env: Mapping[str, str] | None = None,
) -> int:
    """Run the command with ``argv`` (the process's arguments by default); its exit status.

    The storage is the configuration of ``--config``, or a SQLite file of
    ``--database``, over the environment variables (``env``, the
    process's by default). ``console`` and ``hasher`` are for tests: the
    terminal and the default 600,000 rounds otherwise.
    """
    console = console or Console.terminal()
    arguments = parser().parse_args(argv)

    try:
        config = _config(arguments, os.environ if env is None else env)
    except ConfigError as error:
        hint = _OWN_SCRIPT if error.key == "database.connection" else ""

        return _refuse(console, f"{error}{hint}", 1)

    if config.database.kind is DatabaseDriver.MEMORY:
        renamed = (
            " SHIELDON_DATABASE is no longer read: set SHIELDON_DB_PATH (and "
            "SHIELDON_DB_DRIVER=sqlite) in its place."
            if (os.environ if env is None else env).get("SHIELDON_DATABASE")
            else ""
        )

        return _refuse(
            console,
            "Give the database: --config FILE, --database PATH (a SQLite file), or set "
            "SHIELDON_DB_DRIVER and SHIELDON_DB_PATH; the memory driver keeps nothing." + renamed,
            2,
        )

    path = config.database.path
    creates = arguments.command == "migrate" or arguments.task == "create"

    if path is not None and path != ":memory:" and not os.path.exists(path) and not creates:
        # SQLite would make an empty file at a mistyped path, and list no
        # one there or create the Owner where the panel never looks.
        return _refuse(
            console,
            f"{path} does not exist. Check the path; the first account is made "
            "with `shieldon admin create`.",
            1,
        )

    return _run(arguments, config, console, hasher)


def run(
    argv: Sequence[str],
    config: ShieldonConfig,
    *,
    console: Console | None = None,
    hasher: PasswordHasher | None = None,
) -> int:
    """The command on ``config``, for a database the stock command cannot open; its exit status.

    ``argv`` is the command without the storage options (``["migrate"]``,
    ``["admin", "create", "ada"]``...). A site on MySQL or PostgreSQL runs
    it from a script of its own, with its connection::

        objects = {"database.connection": connect}
        config = ShieldonConfig.from_file("shieldon.json", objects=objects)
        raise SystemExit(run(sys.argv[1:], config))
    """
    arguments = parser(storage_options=False).parse_args(argv)

    return _run(arguments, config, console or Console.terminal(), hasher)


def _config(arguments: argparse.Namespace, env: Mapping[str, str]) -> ShieldonConfig:
    """``--database`` and ``--prefix``, over the file, over the environment; parsed once.

    The options are laid into the mapping before it is parsed, so a value
    they replace is never checked. The counters and the panel's sessions
    are kept in memory: the command uses neither, and a ``cache`` driver
    (whose cache only the application's code can give) would stop it.
    """
    data: dict[str, object] = read_file(arguments.config) if arguments.config else {}

    if arguments.database is not None:
        data["database"] = {"driver": DatabaseDriver.SQLITE.value, "path": arguments.database}

    if arguments.prefix is not None:
        _section(data, "database")["prefix"] = arguments.prefix

    data["counters"] = {"driver": "memory"}
    _section(data, "panel")["sessions"] = {"driver": "memory"}

    return ShieldonConfig.from_mapping(data, env)


def _section(data: dict[str, object], name: str) -> dict[str, object]:
    """``data[name]``, made when missing; for a value that is no mapping, one the file keeps.

    The file's value is then left for the parser to refuse, naming its key.
    """
    section = data.setdefault(name, {})

    return section if isinstance(section, dict) else {}


def _run(
    arguments: argparse.Namespace,
    config: ShieldonConfig,
    console: Console,
    hasher: PasswordHasher | None,
) -> int:
    if config.database.kind is DatabaseDriver.MEMORY and arguments.command == "admin":
        return _refuse(
            console,
            "The database driver is memory, which keeps nothing: an account would be gone "
            "when the process exits. Configure database.driver sqlite, mysql or pgsql.",
            2,
        )

    try:
        setup = build(config, hasher=hasher)
    except ConfigError as error:
        return _refuse(console, str(error), 1)

    try:
        tables = setup.migrate()

        if arguments.command == "migrate":
            console.stdout.write(
                f"The tables are ready ({config.database.kind}): {', '.join(tables)}.\n"
                if tables
                else "The memory driver keeps everything in the process: no table to create.\n"
            )

            return 0

        accounts = Accounts(setup.accounts, hasher or PasswordHasher(), setup.clock)

        return AdminCommand(accounts, console).run(arguments)
    except (ValueError, sqlite3.Error) as error:
        return _refuse(console, str(error), 1)
    finally:
        setup.close()


def _refuse(console: Console, message: str, status: int) -> int:
    console.stderr.write(f"error: {message}\n")

    return status
