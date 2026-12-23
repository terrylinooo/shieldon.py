"""An admin panel for the tests: the contract's seed accounts, a frozen clock, fast hashes."""

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Final

from shieldon.access.permissions import Permissions
from shieldon.clock.frozen_clock import FrozenClock
from shieldon.clock.timestamp import Timestamp
from shieldon.enums.role import Role
from shieldon.panel.accounts.account import Account
from shieldon.panel.accounts.account_store import AccountStore
from shieldon.panel.accounts.in_memory_account_store import InMemoryAccountStore
from shieldon.panel.accounts.new_account import NewAccount
from shieldon.panel.accounts.two_factor_record import TwoFactorRecord
from shieldon.panel.auth.password_hasher import PasswordHasher
from shieldon.panel.options import PanelOptions
from shieldon.panel.panel import Panel

ROOT: Final = Path(__file__).resolve().parent.parent.parent
CONTRACT: Final = ROOT / "contracts" / "panel"
SEED: Final[dict[str, Any]] = json.loads((CONTRACT / "seed.json").read_text(encoding="utf-8"))
NOW: Final = Timestamp.of(datetime.fromisoformat(SEED["now"]))
SECRET_KEY: Final = "test-secret-key-0123456789-abcdefghijklmnop"  # noqa: S105
# Few rounds, so a test hashes in no time; the hasher's own tests use the default.
FAST_HASHER: Final = PasswordHasher(iterations=1000)


def timestamp(value: str | None) -> int | None:
    return None if value is None else Timestamp.of(datetime.fromisoformat(value))


def seed_accounts(store: AccountStore, hasher: PasswordHasher = FAST_HASHER) -> None:
    """The seed's five accounts, with their ids, roles, times and second factors."""
    for user in SEED["users"]:
        role = Role(user["role"])
        chosen = None if user["permissions"] is None else Permissions.of(user["permissions"])
        created = timestamp(user["created_at"]) or 0
        account_id = store.insert(
            NewAccount(
                username=user["username"],
                name=user["name"],
                password=hasher.hash(user["password"]),
                role=role,
                permissions=role.grant(chosen),
            ),
            created,
        )
        assert account_id == user["id"]

        if user["two_factor"] is not None:
            store.set_two_factor(
                account_id,
                TwoFactorRecord(
                    secret=user["two_factor"]["secret"],
                    confirmed_at=timestamp(user["two_factor"]["confirmed_at"]),
                    recovery=tuple(user["two_factor"]["recovery_codes"]),
                ),
                created,
            )

        if user["last_login_at"] is not None:
            store.record_login(
                account_id, timestamp(user["last_login_at"]) or 0, user["last_login_ip"]
            )


def password_of(username: str) -> str:
    return str(next(user["password"] for user in SEED["users"] if user["username"] == username))


def make_panel(**options: Any) -> tuple[Panel, FrozenClock]:
    """A panel on the seed's accounts, at the seed's ``now``, over plain HTTP."""
    clock = FrozenClock(NOW)
    accounts = options.pop("accounts", None)

    if accounts is None:
        accounts = InMemoryAccountStore()
        seed_accounts(accounts)

    options.setdefault("secure_cookie", False)
    panel = Panel(
        PanelOptions(
            secret_key=SECRET_KEY, accounts=accounts, clock=clock, hasher=FAST_HASHER, **options
        )
    )

    return panel, clock


def signed_in(panel: Panel, username: str) -> str:
    """A session signed in as ``username``, as the sign-in leaves it: its cookie's id."""
    account = panel.accounts.find_by_username(username)
    assert isinstance(account, Account)
    session_id, session = panel.sessions.start()
    session = panel.auth.sign_in(session, account)
    panel.sessions.save(session_id, session)

    return session_id
