"""The ``shieldon`` command (``python -m shieldon``)."""

import argparse
import os
import sqlite3
from collections.abc import Sequence

from shieldon import __version__
from shieldon.cli.admin import AdminCommand, Console
from shieldon.clock.system_clock import SystemClock
from shieldon.panel.accounts.accounts import Accounts
from shieldon.panel.accounts.sql_account_store import SqlAccountStore
from shieldon.panel.auth.password_hasher import PasswordHasher
from shieldon.panel.storage.panel_schema import PanelSchema
from shieldon.storage.sql.database import Database

DATABASE_VARIABLE = "SHIELDON_DATABASE"


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="shieldon", description="Shieldon, from the command line.")
    root.add_argument("--version", action="version", version=f"shieldon {__version__}")
    commands = root.add_subparsers(dest="command", required=True)
    admin = commands.add_parser(
        "admin",
        help="the admin panel's accounts: create, password or list",
        description=(
            "The admin panel's accounts, in a SQLite database: create one (the only way to "
            "create the first Owner), set a password, or list them."
        ),
    )
    AdminCommand.configure(admin)
    admin.add_argument(
        "--database",
        default=os.environ.get(DATABASE_VARIABLE),
        help=f"the SQLite file of the panel's accounts (default: ${DATABASE_VARIABLE})",
    )
    admin.add_argument(
        "--prefix", default="shieldon_", help="the tables' prefix (default: shieldon_)"
    )

    return root


def main(
    argv: Sequence[str] | None = None,
    *,
    console: Console | None = None,
    hasher: PasswordHasher | None = None,
) -> int:
    """Run the command with ``argv`` (the process's arguments by default); its exit status.

    ``console`` and ``hasher`` are for tests: the terminal and the default
    600,000 rounds otherwise.
    """
    console = console or Console.terminal()
    arguments = parser().parse_args(argv)

    if not arguments.database:
        console.stderr.write(
            "error: Give the SQLite file of the panel's accounts: --database PATH, "
            f"or set {DATABASE_VARIABLE}.\n"
        )

        return 2

    path = str(arguments.database)

    if not os.path.exists(path):
        # SQLite would make an empty file at a mistyped path, and list no
        # one there or create the Owner where the panel never looks.
        if arguments.task != "create":
            console.stderr.write(
                f"error: {path} does not exist. Check the path; the first account is made "
                "with `shieldon admin create`.\n"
            )

            return 1

        # The file holds password hashes and sessions: readable by its owner only.
        try:
            os.close(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
        except OSError as error:
            console.stderr.write(f"error: Cannot create {path}: {error.strerror}\n")

            return 1

    try:
        connection = sqlite3.connect(path)
    except sqlite3.Error as error:
        console.stderr.write(f"error: Cannot open {path}: {error}\n")

        return 1

    try:
        db = Database(connection, arguments.prefix)
        PanelSchema(db).create()
        accounts = Accounts(SqlAccountStore(db), hasher or PasswordHasher(), SystemClock())

        return AdminCommand(accounts, console).run(arguments)
    except (ValueError, sqlite3.Error) as error:
        console.stderr.write(f"error: {error}\n")

        return 1
    finally:
        connection.close()
