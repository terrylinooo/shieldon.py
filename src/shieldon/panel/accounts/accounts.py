"""The rules about the admin panel's accounts."""

import hashlib
import re
import secrets
from typing import Final, final

from shieldon.access.permissions import Permissions
from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.clock import Clock
from shieldon.enums.role import Role
from shieldon.panel.accounts.account import Account
from shieldon.panel.accounts.account_error import AccountError
from shieldon.panel.accounts.account_store import AccountStore
from shieldon.panel.accounts.new_account import NewAccount
from shieldon.panel.auth.password_hasher import PasswordHasher

_USERNAME: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9._@-]{1,63}")


@final
class Accounts:
    """The rules about the admin panel's accounts (PHP: Auth\\Accounts).

    The panel's screens and the ``shieldon admin`` command share them: a
    username is unique and plain, a password has 12 to 256 characters and
    is kept only as a ``PasswordHasher`` hash, an Owner holds every
    permission.
    """

    __slots__ = ("_clock", "_decoy", "_hasher", "_store")

    MIN_PASSWORD: Final = 12
    # Long enough for any passphrase, short enough to keep hashing cheap.
    MAX_PASSWORD: Final = 256
    MAX_NAME: Final = 100

    def __init__(self, store: AccountStore, hasher: PasswordHasher, clock: Clock) -> None:
        self._store = store
        self._hasher = hasher
        self._clock = clock
        self._decoy: str | None = None

    @property
    def store(self) -> AccountStore:
        return self._store

    def find(self, account_id: int) -> Account | None:
        return self._store.find(account_id)

    def find_by_username(self, username: str) -> Account | None:
        return self._store.find_by_username(username.strip())

    def all(self) -> list[Account]:
        return self._store.all()

    def has_owner(self) -> bool:
        return self._store.owners() > 0

    def create(
        self,
        username: str,
        name: str,
        password: str,
        role: Role,
        permissions: Permissions | None = None,
    ) -> Account:
        """Create an account; ``permissions`` None is the role's preset.

        Raise AccountError for a username that is not plain or is taken, a
        password too short or too long, or a name too long.
        """
        username = username.strip()

        if _USERNAME.fullmatch(username) is None:
            raise AccountError(
                "username",
                "A username has 2 to 64 letters, digits, dots, dashes, underscores or @, "
                "and starts with a letter or a digit.",
            )

        if self._store.find_by_username(username) is not None:
            raise AccountError("username", "This username is taken.")

        self.check_password(password)
        account_id = self._store.insert(
            NewAccount(
                username=username,
                name=self._name(name, username),
                password=self._hasher.hash(password),
                role=role,
                permissions=role.grant(permissions),
            ),
            self._now(),
        )

        account = self._store.find(account_id)

        if account is None:
            raise AccountError("username", "The account could not be read back.")

        return account

    def update(
        self, account: Account, name: str, role: Role, permissions: Permissions | None = None
    ) -> Account:
        """Change the account's name, role and permissions (None: the role's preset).

        Raise AccountError for a name too long, or for the last Owner given
        another role.
        """
        name = self._name(name, account.username)

        if role is not Role.OWNER:
            self._unless_last_owner(
                account,
                "role",
                "The last Owner cannot be given another role: make someone else an Owner first.",
            )

        self._store.update(account.id, name, role, role.grant(permissions), self._now())

        return self._store.find(account.id) or account

    def delete(self, account: Account) -> None:
        """Delete the account; its sessions end. AccountError for the last Owner."""
        self._unless_last_owner(
            account,
            "account",
            "The last Owner cannot be deleted: make someone else an Owner first.",
        )
        self._store.delete(account.id)

    def _unless_last_owner(self, account: Account, field: str, message: str) -> None:
        """AccountError when ``account`` is the one Owner left.

        PHP holds the Owners' rows locked in a transaction meanwhile; here
        two Owners removing each other at the same moment can both pass.
        """
        current = self._store.find(account.id)

        if current is not None and current.role is Role.OWNER and self._store.owners() <= 1:
            raise AccountError(field, message)

    def set_password(self, account: Account, password: str) -> None:
        """Raise AccountError when the password is too short or too long.

        The account's sessions end with the change: each keeps a
        fingerprint of the old hash (``fingerprint()``).
        """
        self.check_password(password)
        self._store.set_password(account.id, self._hasher.hash(password), self._now())

    def verify_password(self, account: Account, password: str) -> bool:
        hashed = self._store.password(account.id)

        return hashed is not None and self._hasher.verify(password, hashed)

    def attempt(self, username: str, password: str) -> Account | None:
        """The account ``username`` names, if ``password`` is its password.

        An unknown username costs one hash check too, against a decoy hash
        made once with the hasher's count, so the time taken does not say
        whether it exists (PHP checks another account's hash).
        A right password whose hash has a lower count than the hasher's is
        hashed again; one with a higher count is kept.
        """
        account = None if len(password) > self.MAX_PASSWORD else self.find_by_username(username)

        if account is None:
            self._hasher.verify(password, self._decoy_hash())

            return None

        hashed = self._store.password(account.id) or ""

        if not self._hasher.verify(password, hashed):
            return None

        if self._hasher.needs_rehash(hashed):
            self._store.set_password(account.id, self._hasher.hash(password), self._now())

        return account

    def fingerprint(self, account: Account) -> str:
        """A fingerprint of the password hash: a session keeps it, and ends when it changes."""
        return hashlib.sha256((self._store.password(account.id) or "").encode()).hexdigest()

    def record_login(self, account: Account, ip: str | None) -> None:
        self._store.record_login(account.id, self._now(), ip)

    @classmethod
    def check_password(cls, password: str) -> None:
        """Raise AccountError when ``password`` is shorter than 12 or longer than 256 characters."""
        if len(password) < cls.MIN_PASSWORD:
            raise AccountError(
                "password", f"A password has at least {cls.MIN_PASSWORD} characters."
            )

        if len(password) > cls.MAX_PASSWORD:
            raise AccountError("password", f"A password has at most {cls.MAX_PASSWORD} characters.")

    def _decoy_hash(self) -> str:
        if self._decoy is None:
            self._decoy = self._hasher.hash(secrets.token_urlsafe(32))

        return self._decoy

    def _name(self, name: str, username: str) -> str:
        name = name.strip()

        if len(name) > self.MAX_NAME:
            raise AccountError("name", f"A name has at most {self.MAX_NAME} characters.")

        return name or username

    def _now(self) -> int:
        return Timestamp.of(self._clock.now())
