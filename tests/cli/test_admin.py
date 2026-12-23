"""``shieldon admin``: the panel's accounts from the command line."""

import getpass
import io
import runpy
import sqlite3
import stat
from collections.abc import Iterator
from pathlib import Path

import pytest
from tests.fakes.panels import FAST_HASHER

from shieldon import __version__
from shieldon.access.permissions import Permissions
from shieldon.cli.admin import Console, run_admin
from shieldon.cli.main import main
from shieldon.clock.frozen_clock import FrozenClock
from shieldon.enums.role import Role
from shieldon.panel.accounts.accounts import Accounts
from shieldon.panel.accounts.in_memory_account_store import InMemoryAccountStore
from shieldon.panel.accounts.sql_account_store import SqlAccountStore
from shieldon.storage.sql.database import Database

PASSWORD = "a long enough password"  # noqa: S105 -- a sample


class Terminal:
    """A console whose input is scripted and whose output is kept."""

    def __init__(
        self, stdin: str = "", passwords: tuple[str, ...] = (), interactive: bool = False
    ) -> None:
        self.stdout = io.StringIO()
        self.stderr = io.StringIO()
        self.prompts: list[str] = []
        self._passwords = list(passwords)
        self.console = Console(io.StringIO(stdin), self.stdout, self.stderr, self._ask, interactive)

    def _ask(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return self._passwords.pop(0)


@pytest.fixture
def database(tmp_path: Path) -> str:
    return str(tmp_path / "panel.sqlite")


@pytest.fixture
def accounts() -> Accounts:
    return Accounts(InMemoryAccountStore(), FAST_HASHER, FrozenClock(1_764_590_400))


def stored(database: str) -> Iterator[tuple[str, str, str]]:
    connection = sqlite3.connect(database)
    try:
        store = SqlAccountStore(Database(connection))
        for account in store.all():
            yield account.username, account.role.value, store.password(account.id) or ""
    finally:
        connection.close()


def test_creates_the_first_owner_in_a_sqlite_file(database: str) -> None:
    terminal = Terminal(passwords=(PASSWORD, PASSWORD))
    status = main(
        ["admin", "create", "Ada", "--name", "Ada L.", "--database", database],
        console=terminal.console,
    )

    assert status == 0
    assert terminal.stdout.getvalue() == (
        'The Owner "ada" is created. Sign in at the panel\'s /login page.\n'
    )
    assert terminal.prompts == ["Password (at least 12 characters): ", "Password again: "]

    ((username, role, hashed),) = stored(database)

    assert (username, role) == ("ada", "owner")
    assert hashed.startswith("$pbkdf2-sha256$i=600000$")
    assert PASSWORD not in terminal.stdout.getvalue() + terminal.stderr.getvalue()


def test_reads_the_database_from_the_environment(database: str) -> None:
    terminal = Terminal(stdin=PASSWORD + "\n")

    assert (
        main(
            ["admin", "create", "vera", "--role", "viewer", "--password-stdin"],
            console=terminal.console,
            hasher=FAST_HASHER,
            env={"SHIELDON_DB_PATH": database},
        )
        == 0
    )
    assert [(username, role) for username, role, _ in stored(database)] == [("vera", "viewer")]
    assert 'The Viewer "vera" is created.' in terminal.stdout.getvalue()


def test_resets_a_password(database: str) -> None:
    create = Terminal(stdin=PASSWORD + "\n")
    main(
        ["admin", "create", "ada", "--password-stdin", "--database", database],
        console=create.console,
        hasher=FAST_HASHER,
    )
    reset = Terminal(passwords=("a brand new password", "a brand new password"))

    assert (
        main(
            ["admin", "password", "ADA", "--database", database],
            console=reset.console,
            hasher=FAST_HASHER,
        )
        == 0
    )
    assert reset.stdout.getvalue() == 'The password of "ada" is changed; its sessions have ended.\n'

    ((_, _, hashed),) = stored(database)

    assert FAST_HASHER.verify("a brand new password", hashed)


def test_needs_a_database() -> None:
    terminal = Terminal()

    assert main(["admin", "list"], console=terminal.console, env={}) == 2
    assert terminal.stderr.getvalue() == (
        "error: Give the database: --config FILE, --database PATH (a SQLite file), or set "
        "SHIELDON_DB_DRIVER and SHIELDON_DB_PATH; the memory driver keeps nothing.\n"
    )


def test_creates_a_new_database_readable_by_its_owner_only(database: str) -> None:
    terminal = Terminal(stdin=PASSWORD + "\n")

    assert (
        main(
            ["admin", "create", "ada", "--password-stdin", "--database", database],
            console=terminal.console,
            hasher=FAST_HASHER,
        )
        == 0
    )
    assert stat.S_IMODE(Path(database).stat().st_mode) == 0o600


@pytest.mark.parametrize("task", ["list", "password"])
def test_refuses_a_database_that_does_not_exist_but_to_create_one(database: str, task: str) -> None:
    terminal = Terminal()

    assert main(["admin", task, "ada", "--database", database], console=terminal.console) == 1
    assert terminal.stderr.getvalue() == (
        f"error: {database} does not exist. Check the path; the first account is made "
        "with `shieldon admin create`.\n"
    )
    assert not Path(database).exists()


def test_says_when_the_database_cannot_be_created(tmp_path: Path) -> None:
    terminal = Terminal()
    path = str(tmp_path / "missing" / "x.db")

    assert main(["admin", "create", "ada", "--database", path], console=terminal.console) == 1
    assert terminal.stderr.getvalue() == (
        f"error: database.path: Cannot create {path}: No such file or directory\n"
    )


def test_says_when_the_prefix_is_not_one(database: str) -> None:
    terminal = Terminal()

    assert (
        main(
            ["admin", "create", "ada", "--database", database, "--prefix", "no-dash"],
            console=terminal.console,
        )
        == 1
    )
    assert "The table prefix must be empty" in terminal.stderr.getvalue()


def test_says_when_the_file_is_not_a_database(tmp_path: Path) -> None:
    path = tmp_path / "notes.txt"
    path.write_text("not a database, " * 100)
    terminal = Terminal()

    assert main(["admin", "list", "--database", str(path)], console=terminal.console) == 1
    assert terminal.stderr.getvalue().startswith("error: ")


def test_cannot_open_a_directory_as_a_database(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def refuse(path: str, **options: object) -> sqlite3.Connection:
        raise sqlite3.OperationalError("unable to open database file")

    monkeypatch.setattr(sqlite3, "connect", refuse)
    terminal = Terminal()

    assert main(["admin", "list", "--database", str(tmp_path)], console=terminal.console) == 1
    assert terminal.stderr.getvalue() == (
        f"error: database.path: Cannot open {tmp_path}: unable to open database file\n"
    )


def test_lists_the_accounts(accounts: Accounts) -> None:
    accounts.create("ada", "Ada Admin", PASSWORD, Role.OWNER)
    vera = accounts.create("vera", "Vera", PASSWORD, Role.VIEWER)
    accounts.record_login(vera, "192.0.2.7")
    accounts.create("nora", "Nora", PASSWORD, Role.VIEWER)
    terminal = Terminal()

    assert run_admin(["list"], accounts, terminal.console) == 0
    assert terminal.stdout.getvalue().splitlines() == [
        "Username  Name       Role    2FA  Last sign-in",
        "ada       Ada Admin  Owner   off  never",
        "nora      Nora       Viewer  off  never",
        "vera      Vera       Viewer  off  2025-12-01 12:00 UTC from 192.0.2.7",
    ]


def test_marks_custom_permissions_and_says_when_there_is_no_one(accounts: Accounts) -> None:
    empty = Terminal()

    assert run_admin(["list"], accounts, empty.console) == 0
    assert empty.stdout.getvalue() == (
        "No accounts yet. Create the first Owner: shieldon admin create <username>\n"
    )

    accounts.create("nora", "", PASSWORD, Role.VIEWER, Permissions.none())
    listed = Terminal()
    run_admin(["list"], accounts, listed.console)

    assert "Viewer (custom)" in listed.stdout.getvalue()


def test_asks_for_the_username_on_a_terminal(accounts: Accounts) -> None:
    terminal = Terminal(stdin="ada\n", passwords=(PASSWORD, PASSWORD), interactive=True)

    assert run_admin(["create"], accounts, terminal.console) == 0
    assert terminal.stdout.getvalue().startswith('Username: The Owner "ada" is created.')


@pytest.mark.parametrize("task", ["create", "password"])
def test_needs_a_username(accounts: Accounts, task: str) -> None:
    terminal = Terminal(interactive=False)

    assert run_admin([task], accounts, terminal.console) == 1
    assert terminal.stderr.getvalue() == "error: Give a username.\n"


def test_refuses_an_unknown_account(accounts: Accounts) -> None:
    terminal = Terminal()

    assert run_admin(["password", "nobody"], accounts, terminal.console) == 1
    assert terminal.stderr.getvalue() == 'error: There is no account "nobody".\n'


def test_refuses_two_passwords_that_differ(accounts: Accounts) -> None:
    accounts.create("ada", "", PASSWORD, Role.OWNER)

    for task in (["create", "alan"], ["password", "ada"]):
        terminal = Terminal(passwords=(PASSWORD, PASSWORD + "!"))
        assert run_admin(task, accounts, terminal.console) == 1
        assert terminal.stderr.getvalue() == "error: The two passwords differ.\n"

    assert accounts.find_by_username("alan") is None


def test_refuses_a_short_password_without_asking_twice(accounts: Accounts) -> None:
    terminal = Terminal(passwords=("",))

    assert run_admin(["create", "ada"], accounts, terminal.console) == 1
    assert terminal.stderr.getvalue() == "error: A password has at least 12 characters.\n"
    assert len(terminal.prompts) == 1


def test_refuses_what_the_rules_refuse(accounts: Accounts) -> None:
    accounts.create("ada", "", PASSWORD, Role.OWNER)
    terminal = Terminal(stdin=PASSWORD + "\n")

    assert run_admin(["create", "ada", "--password-stdin"], accounts, terminal.console) == 1
    assert terminal.stderr.getvalue() == "error: This username is taken.\n"


def test_reads_the_password_line_without_its_end(accounts: Accounts) -> None:
    terminal = Terminal(stdin=PASSWORD + "\r\nnext line\n")

    assert run_admin(["create", "ada", "--password-stdin"], accounts, terminal.console) == 0

    ada = accounts.find_by_username("ada")

    assert ada is not None
    assert accounts.verify_password(ada, PASSWORD)


def test_uses_the_terminal_by_default(
    accounts: Accounts, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run_admin(["list"], accounts) == 0
    assert "No accounts yet" in capsys.readouterr().out
    assert Console.terminal().getpass is getpass.getpass


def test_shows_its_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exited:
        main(["--version"])

    assert exited.value.code == 0
    assert capsys.readouterr().out == f"shieldon {__version__}\n"


def test_runs_as_python_m_shieldon(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.argv", ["shieldon", "--version"])

    with pytest.raises(SystemExit) as exited:
        runpy.run_module("shieldon", run_name="__main__")

    assert exited.value.code == 0
    assert capsys.readouterr().out == f"shieldon {__version__}\n"
