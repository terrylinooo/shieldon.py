"""``shieldon admin``: the admin panel's accounts from the command line."""

import argparse
import getpass
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TextIO, final

from shieldon.enums.role import Role
from shieldon.panel.accounts.account import Account
from shieldon.panel.accounts.account_error import AccountError
from shieldon.panel.accounts.accounts import Accounts

TASKS = ("create", "password", "list")


@final
@dataclass(frozen=True, slots=True)
class Console:
    """Where the command reads and writes: the terminal, or a test's streams."""

    stdin: TextIO
    stdout: TextIO
    stderr: TextIO
    getpass: Callable[[str], str]
    interactive: bool

    @classmethod
    def terminal(cls) -> "Console":
        """The process's own streams, with ``getpass`` for passwords."""
        return cls(sys.stdin, sys.stdout, sys.stderr, getpass.getpass, sys.stdin.isatty())


@final
class AdminCommand:
    """The admin panel's accounts from the command line (PHP: ``artisan shieldon:admin``).

    The only way to create the first Owner (the panel has no sign-up), and
    the way back in after a lost password. Passwords are asked for without
    echo, or read from standard input with ``--password-stdin`` (for
    scripts); they are never shown.
    """

    __slots__ = ("_accounts", "_console")

    def __init__(self, accounts: Accounts, console: Console) -> None:
        self._accounts = accounts
        self._console = console

    @staticmethod
    def configure(parser: argparse.ArgumentParser) -> None:
        parser.add_argument("task", choices=TASKS, help="create an account, set a password, list")
        parser.add_argument("username", nargs="?", help="the account's username")
        parser.add_argument("--name", default="", help="the display name (create)")
        parser.add_argument(
            "--role",
            choices=[role.value for role in Role],
            default=Role.OWNER.value,
            help="the role (create; owner by default)",
        )
        parser.add_argument(
            "--password-stdin",
            action="store_true",
            help="read the password from standard input instead of asking",
        )

    def run(self, arguments: argparse.Namespace) -> int:
        task = str(arguments.task)

        try:
            if task == "create":
                return self._create(arguments)

            if task == "password":
                return self._password(arguments)

            return self._list()
        except AccountError as error:
            return self._refuse(str(error))

    def _create(self, arguments: argparse.Namespace) -> int:
        role = Role(arguments.role)
        username = self._username(arguments)

        if username is None:
            return self._refuse("Give a username.")

        password = self._new_password(arguments)

        if password is None:
            return 1

        account = self._accounts.create(username, str(arguments.name), password, role)
        self._say(
            f'The {role.name.capitalize()} "{account.username}" is created. '
            "Sign in at the panel's /login page."
        )

        return 0

    def _password(self, arguments: argparse.Namespace) -> int:
        username = self._username(arguments)
        account = None if username is None else self._accounts.find_by_username(username)

        if account is None:
            return self._refuse(
                "Give a username." if username is None else f'There is no account "{username}".'
            )

        password = self._new_password(arguments)

        if password is None:
            return 1

        self._accounts.set_password(account, password)
        self._say(f'The password of "{account.username}" is changed; its sessions have ended.')

        return 0

    def _list(self) -> int:
        accounts = self._accounts.all()

        if not accounts:
            self._say("No accounts yet. Create the first Owner: shieldon admin create <username>")

            return 0

        rows = [("Username", "Name", "Role", "2FA", "Last sign-in"), *map(_row, accounts)]
        widths = [max(len(row[column]) for row in rows) for column in range(5)]

        for row in rows:
            self._say(
                "  ".join(
                    cell.ljust(width) for cell, width in zip(row, widths, strict=True)
                ).rstrip()
            )

        return 0

    def _username(self, arguments: argparse.Namespace) -> str | None:
        username = str(arguments.username or "").strip()

        if not username and self._console.interactive:
            self._console.stdout.write("Username: ")
            self._console.stdout.flush()
            username = self._console.stdin.readline().strip()

        return username or None

    def _new_password(self, arguments: argparse.Namespace) -> str | None:
        """The new password, from standard input or asked twice without echo."""
        if arguments.password_stdin:
            password = self._console.stdin.readline().rstrip("\r\n")
        else:
            password = self._console.getpass(
                f"Password (at least {Accounts.MIN_PASSWORD} characters): "
            )

            if password and password != self._console.getpass("Password again: "):
                self._refuse("The two passwords differ.")

                return None

        try:
            Accounts.check_password(password)
        except AccountError as error:
            self._refuse(str(error))

            return None

        return password

    def _say(self, line: str) -> None:
        self._console.stdout.write(line + "\n")

    def _refuse(self, message: str) -> int:
        self._console.stderr.write(f"error: {message}\n")

        return 1


def _row(account: Account) -> tuple[str, str, str, str, str]:
    last = (
        "never"
        if account.last_login_at is None
        else datetime.fromtimestamp(account.last_login_at, UTC).strftime("%Y-%m-%d %H:%M UTC")
        + f" from {account.last_login_ip}"
    )

    return (
        account.username,
        account.name,
        account.role.name.capitalize() + (" (custom)" if account.is_custom() else ""),
        "on" if account.two_factor else "off",
        last,
    )


def run_admin(argv: Sequence[str], accounts: Accounts, console: Console | None = None) -> int:
    """``shieldon admin`` on accounts of your own (MySQL, PostgreSQL...); its exit status.

    For a site whose accounts are not in a SQLite file, a script of its
    own runs the command::

        accounts = Accounts(SqlAccountStore(db), PasswordHasher(), SystemClock())
        raise SystemExit(run_admin(sys.argv[1:], accounts))
    """
    parser = argparse.ArgumentParser(prog="shieldon admin")
    AdminCommand.configure(parser)

    return AdminCommand(accounts, console or Console.terminal()).run(parser.parse_args(argv))
