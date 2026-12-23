"""Whether an account's role must use two-factor authentication."""

from typing import final

from shieldon.panel.accounts.account import Account
from shieldon.panel.auth.two_factor_policy_store import TwoFactorPolicyStore


@final
class TwoFactorPolicy:
    """Whether an account's role must use two-factor authentication (PHP: Auth\\TwoFactorPolicy).

    An account of such a role without it is signed in to the
    ``two_factor_setup`` state after its password, and reaches only the
    operations marked ``setup`` until it is on.
    """

    __slots__ = ("_store",)

    def __init__(self, store: TwoFactorPolicyStore) -> None:
        self._store = store

    @property
    def store(self) -> TwoFactorPolicyStore:
        return self._store

    def requires(self, account: Account) -> bool:
        return account.role in self._store.roles()
