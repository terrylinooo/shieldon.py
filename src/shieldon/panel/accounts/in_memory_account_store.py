"""An AccountStore in memory."""

import threading
from dataclasses import dataclass, replace
from typing import final

from shieldon.access.permissions import Permissions
from shieldon.enums.role import Role
from shieldon.panel.accounts.account import Account
from shieldon.panel.accounts.new_account import NewAccount
from shieldon.panel.accounts.two_factor_record import TwoFactorRecord


@final
@dataclass(slots=True)
class _Row:
    account: Account
    password: str
    two_factor: TwoFactorRecord
    updated_at: int


@final
class InMemoryAccountStore:
    """An ``AccountStore`` in memory, for tests and a panel that needs no lasting accounts.

    Everything is lost when the process ends; use ``SqlAccountStore`` to
    keep accounts. Safe to share between threads.
    """

    __slots__ = ("_lock", "_next_id", "_rows")

    def __init__(self) -> None:
        self._rows: dict[int, _Row] = {}
        self._next_id = 1
        self._lock = threading.Lock()

    def find(self, account_id: int) -> Account | None:
        with self._lock:
            row = self._rows.get(account_id)

            return None if row is None else self._account(row)

    def find_by_username(self, username: str) -> Account | None:
        with self._lock:
            row = self._by_username(username.lower())

            return None if row is None else self._account(row)

    def all(self) -> list[Account]:
        with self._lock:
            accounts = [self._account(row) for row in self._rows.values()]

        return sorted(accounts, key=lambda account: account.username)

    def owners(self) -> int:
        with self._lock:
            return sum(1 for row in self._rows.values() if row.account.role is Role.OWNER)

    def insert(self, account: NewAccount, now: int) -> int:
        username = account.username.lower()

        with self._lock:
            if self._by_username(username) is not None:
                msg = f'The username "{username}" is taken.'
                raise ValueError(msg)

            account_id = self._next_id
            self._next_id += 1
            self._rows[account_id] = _Row(
                Account(
                    id=account_id,
                    username=username,
                    name=account.name,
                    role=account.role,
                    permissions=account.permissions,
                    two_factor=False,
                    last_login_at=None,
                    last_login_ip=None,
                    created_at=now,
                ),
                account.password,
                TwoFactorRecord(),
                now,
            )

            return account_id

    def update(
        self, account_id: int, name: str, role: Role, permissions: Permissions, now: int
    ) -> None:
        with self._lock:
            row = self._rows.get(account_id)

            if row is not None:
                row.account = replace(row.account, name=name, role=role, permissions=permissions)
                row.updated_at = now

    def delete(self, account_id: int) -> None:
        with self._lock:
            self._rows.pop(account_id, None)

    def password(self, account_id: int) -> str | None:
        with self._lock:
            row = self._rows.get(account_id)

            return None if row is None else row.password

    def set_password(self, account_id: int, hashed: str, now: int) -> None:
        with self._lock:
            row = self._rows.get(account_id)

            if row is not None:
                row.password = hashed
                row.updated_at = now

    def two_factor(self, account_id: int) -> TwoFactorRecord:
        with self._lock:
            row = self._rows.get(account_id)

            return TwoFactorRecord() if row is None else row.two_factor

    def set_two_factor(self, account_id: int, record: TwoFactorRecord, now: int) -> None:
        with self._lock:
            row = self._rows.get(account_id)

            if row is not None:
                row.two_factor = record
                row.updated_at = now

    def use_step(self, account_id: int, step: int) -> bool:
        with self._lock:
            row = self._rows.get(account_id)

            if row is None or (
                row.two_factor.last_step is not None and row.two_factor.last_step >= step
            ):
                return False

            row.two_factor = replace(row.two_factor, last_step=step)

            return True

    def swap_recovery(
        self, account_id: int, before: tuple[str, ...], after: tuple[str, ...]
    ) -> bool:
        with self._lock:
            row = self._rows.get(account_id)

            if row is None or row.two_factor.recovery != before:
                return False

            row.two_factor = replace(row.two_factor, recovery=after)

            return True

    def record_login(self, account_id: int, now: int, ip: str | None) -> None:
        with self._lock:
            row = self._rows.get(account_id)

            if row is not None:
                row.account = replace(row.account, last_login_at=now, last_login_ip=ip)

    def _by_username(self, username: str) -> _Row | None:
        return next((row for row in self._rows.values() if row.account.username == username), None)

    @staticmethod
    def _account(row: _Row) -> Account:
        """The account as read: two-factor on only once its setup is confirmed."""
        return replace(row.account, two_factor=row.two_factor.confirmed_at is not None)
