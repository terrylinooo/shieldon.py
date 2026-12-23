"""Where the roles that must use two-factor authentication are kept."""

from collections.abc import Sequence
from typing import Protocol

from shieldon.enums.role import Role


class TwoFactorPolicyStore(Protocol):
    """Where the roles an Owner requires two-factor authentication of are kept.

    PHP keeps them in its files table beside the logo; not a setting: only
    Owners change them, and the firewall never reads them.
    """

    def roles(self) -> list[Role]:
        """The roles, in the order of ``Role``."""
        ...

    def put(self, roles: Sequence[Role], now: int) -> None: ...
