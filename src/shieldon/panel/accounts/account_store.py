"""Where the admin panel's accounts are kept."""

from typing import Protocol

from shieldon.access.permissions import Permissions
from shieldon.enums.role import Role
from shieldon.panel.accounts.account import Account
from shieldon.panel.accounts.new_account import NewAccount
from shieldon.panel.accounts.two_factor_record import TwoFactorRecord


class AccountStore(Protocol):
    """Where the admin panel's accounts are kept (PHP: Laravel\\Storage\\AccountStore).

    A username is stored, and looked up, in lower case. Secrets go in
    already hashed or sealed, and come out only through the methods named
    after them. Times are Unix timestamps. ``Accounts`` holds the rules
    about accounts; a store only keeps them.
    """

    def find(self, account_id: int) -> Account | None: ...

    def find_by_username(self, username: str) -> Account | None: ...

    def all(self) -> list[Account]:
        """Every account, by username."""
        ...

    def owners(self) -> int:
        """How many accounts are Owners."""
        ...

    def insert(self, account: NewAccount, now: int) -> int:
        """Store a new account; its id, the next one. ValueError when the username is taken."""
        ...

    def update(
        self, account_id: int, name: str, role: Role, permissions: Permissions, now: int
    ) -> None:
        """Change an account's name, role and permissions."""
        ...

    def delete(self, account_id: int) -> None:
        """Delete the account; nothing when there is no such account."""
        ...

    def password(self, account_id: int) -> str | None:
        """The account's password hash; None when there is no such account."""
        ...

    def set_password(self, account_id: int, hashed: str, now: int) -> None: ...

    def two_factor(self, account_id: int) -> TwoFactorRecord:
        """The account's second factor; the empty record when it has none."""
        ...

    def set_two_factor(self, account_id: int, record: TwoFactorRecord, now: int) -> None: ...

    def use_step(self, account_id: int, step: int) -> bool:
        """Move the last TOTP step used to ``step`` if it is later than the one stored.

        Of two requests with the same code, one wins: True for it.
        """
        ...

    def swap_recovery(
        self, account_id: int, before: tuple[str, ...], after: tuple[str, ...]
    ) -> bool:
        """Replace the recovery codes' hashes only if they are still ``before``.

        A code used twice at once works once: True for that one.
        """
        ...

    def record_login(self, account_id: int, now: int, ip: str | None) -> None: ...
