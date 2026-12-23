"""Who is signed in to the admin panel, for one request."""

from dataclasses import dataclass
from typing import final

from shieldon.access.permissions import Permissions
from shieldon.panel.accounts.account import Account


@final
@dataclass(frozen=True, slots=True)
class PanelActor:
    """Who is signed in to the admin panel, for one request (PHP: Auth\\PanelActor).

    The permissions are read from the account on every request.
    ``must_set_up_two_factor``: signed in with a password only, by a role
    that must use two-factor authentication; such an actor may do nothing
    but set it up (the operations marked ``setup``).
    """

    account: Account
    permissions: Permissions
    must_set_up_two_factor: bool = False

    def can(self, permission: str) -> bool:
        return not self.must_set_up_two_factor and self.permissions.has(permission)
