"""An account about to be stored."""

from dataclasses import dataclass, field
from typing import final

from shieldon.access.permissions import Permissions
from shieldon.enums.role import Role


@final
@dataclass(frozen=True, slots=True)
class NewAccount:
    """An account about to be stored: what ``AccountStore.insert()`` takes.

    ``password`` is the hash (``PasswordHasher.hash()``), never the
    password itself.
    """

    username: str
    name: str
    password: str = field(repr=False)
    role: Role
    permissions: Permissions
