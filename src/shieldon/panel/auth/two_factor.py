"""An account's second factor: a TOTP secret and single-use recovery codes."""

from dataclasses import replace
from typing import TypedDict, final

from shieldon.auth.recovery_codes import RecoveryCodes
from shieldon.auth.totp import Totp
from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.clock import Clock
from shieldon.contracts.secret_box import SecretBox
from shieldon.enums.two_factor_method import TwoFactorMethod
from shieldon.panel.accounts.account import Account
from shieldon.panel.accounts.account_error import AccountError
from shieldon.panel.accounts.account_store import AccountStore
from shieldon.panel.accounts.two_factor_record import TwoFactorRecord
from shieldon.settings.unreadable_secret import UnreadableSecret


class NewSecret(TypedDict):
    """A secret just begun, to show once: base32, and its otpauth URI for a QR code."""

    secret: str
    uri: str


@final
class TwoFactor:
    """An account's second factor (PHP: Auth\\TwoFactor).

    A TOTP secret sealed with the panel's ``SecretBox``, and ten
    single-use recovery codes kept as SHA-256 hashes (``RecoveryCodes``).
    Setting it up takes two steps: ``begin()`` stores a new secret, not
    yet in force, and hands back the secret and its otpauth URI;
    ``confirm()`` turns it on once a code from the app matches, and hands
    back the recovery codes. Neither is kept in clear anywhere else, nor
    logged.
    """

    __slots__ = ("_box", "_clock", "_issuer", "_store")

    def __init__(self, store: AccountStore, box: SecretBox, clock: Clock, issuer: str) -> None:
        self._store = store
        self._box = box
        self._clock = clock
        self._issuer = issuer

    def begin(self, account: Account) -> NewSecret:
        """A new secret for ``account``, in force once confirmed; it replaces one begun before.

        Raise AccountError (``two_factor``) while one is in force.
        """
        if account.two_factor:
            raise AccountError(
                "two_factor", "Two-factor authentication is already on: turn it off first."
            )

        secret = Totp.secret()
        self._store.set_two_factor(
            account.id, TwoFactorRecord(secret=self._box.seal(secret)), self._now()
        )

        return {"secret": secret, "uri": Totp.uri(secret, self._issuer, account.username)}

    def confirm(self, account: Account, code: str) -> list[str] | None:
        """Turn the secret begun on with a code from the app: the recovery codes.

        None when the code does not match, or nothing was begun.
        """
        stored = self._store.two_factor(account.id)
        secret = self._open(stored.secret)

        if account.two_factor or secret is None:
            return None

        now = self._now()
        step = Totp.verify(secret, code, now, stored.last_step)

        if step is None:
            return None

        codes = RecoveryCodes.generate()
        self._store.set_two_factor(
            account.id,
            replace(
                stored,
                confirmed_at=now,
                recovery=tuple(RecoveryCodes.hash_all(codes)),
                last_step=step,
            ),
            now,
        )

        return codes

    def regenerate(self, account: Account) -> list[str]:
        """New recovery codes in place of the old ones.

        Raise AccountError (``two_factor``) when two-factor authentication is off.
        """
        if not account.two_factor:
            raise AccountError("two_factor", "Two-factor authentication is off.")

        codes = RecoveryCodes.generate()
        stored = self._store.two_factor(account.id)
        self._store.set_two_factor(
            account.id, replace(stored, recovery=tuple(RecoveryCodes.hash_all(codes))), self._now()
        )

        return codes

    def disable(self, account: Account) -> None:
        """Turn it off and forget the secret and the codes."""
        self._store.set_two_factor(account.id, TwoFactorRecord(), self._now())

    def verify(self, account: Account, code: str) -> TwoFactorMethod | None:
        """Which second factor ``code`` is, then used up; None when it is neither.

        The app's current code, never used before (its time step is kept),
        or one of the recovery codes, which is then gone. Of two requests
        with the same code at once, one passes.
        """
        stored = self._store.two_factor(account.id)
        secret = self._open(stored.secret)

        if stored.confirmed_at is None or secret is None:
            return None

        step = Totp.verify(secret, code, self._now(), stored.last_step)

        if step is not None:
            return TwoFactorMethod.TOTP if self._store.use_step(account.id, step) else None

        left = RecoveryCodes.redeem(stored.recovery, code)

        if left is not None and self._store.swap_recovery(account.id, stored.recovery, tuple(left)):
            return TwoFactorMethod.RECOVERY_CODE

        return None

    def recovery_left(self, account: Account) -> int:
        return len(self._store.two_factor(account.id).recovery)

    def _open(self, sealed: str | None) -> str | None:
        """The secret, or None: none, or sealed with another key (the account sets it up again)."""
        if sealed is None:
            return None

        try:
            secret = self._box.open(sealed)
            Totp.code(secret, 0)
        except (UnreadableSecret, ValueError):
            return None

        return secret

    def _now(self) -> int:
        return Timestamp.of(self._clock.now())
