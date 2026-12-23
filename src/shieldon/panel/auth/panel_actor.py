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
    """

    account: Account
    permissions: Permissions
