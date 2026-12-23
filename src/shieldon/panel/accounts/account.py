"""One of the admin panel's own accounts."""

from dataclasses import dataclass
from typing import final

from shieldon.access.permissions import Permissions
from shieldon.enums.role import Role


@final
@dataclass(frozen=True, slots=True)
class Account:
    """One of the admin panel's own accounts, as an AccountStore reads it (PHP: Auth\\Account).

    It holds no secret: the password hash, the TOTP secret and the
    recovery codes stay in the store, read only where they are checked.
    Times are Unix timestamps.
    """

    id: int
    username: str
    name: str
    role: Role
    permissions: Permissions
    two_factor: bool
    last_login_at: int | None
    last_login_ip: str | None
    created_at: int

    def is_custom(self) -> bool:
        """Whether the permissions were ticked by hand rather than the role's preset."""
        return not self.permissions.equals(self.role.grant())
