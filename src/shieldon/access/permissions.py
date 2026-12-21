"""A set of "resource:action" permissions."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Self, final

from shieldon import _php
from shieldon.enums.access_action import AccessAction
from shieldon.enums.access_resource import AccessResource

_MATRIX = tuple(
    resource.permission(action) for resource in AccessResource for action in resource.actions()
)
_VALID = frozenset(_MATRIX)


@final
@dataclass(frozen=True, slots=True, init=False)
class Permissions:
    """A set of "resource:action" permissions (rules:create, edge:sync).

    Each is one of the matrix ``AccessResource.actions()`` defines. Kept in
    matrix order, without duplicates, so two equal sets compare and
    serialise alike. Build it with ``all()``, ``none()``, ``of()`` or
    ``lenient()``; ``Permissions(...)`` is ``of()``.
    """

    _list: tuple[str, ...]

    def __init__(self, permissions: Iterable[object] = ()) -> None:
        """Raise ValueError when one is not a permission of the matrix.

        Raise TypeError when ``permissions`` is one string rather than a list.
        """
        _php.refuse_one_string(permissions, "The permissions")
        wanted: set[str] = set()

        for permission in permissions:
            if not isinstance(permission, str) or not self.is_valid(permission):
                given = permission if isinstance(permission, str) else _php.debug_type(permission)
                msg = f'"{given}" is not a permission; use "resource:action", such as "rules:view".'
                raise ValueError(msg)
            wanted.add(permission)

        object.__setattr__(self, "_list", tuple(p for p in _MATRIX if p in wanted))

    @staticmethod
    def matrix() -> list[str]:
        """Every permission of the matrix, in its order."""
        return list(_MATRIX)

    @classmethod
    def all(cls) -> Self:
        return cls(_MATRIX)

    @classmethod
    def none(cls) -> Self:
        return cls(())

    @classmethod
    def of(cls, permissions: Iterable[object]) -> Self:
        """Raise ValueError when one is not a permission of the matrix."""
        return cls(permissions)

    @classmethod
    def lenient(cls, permissions: Iterable[object]) -> Self:
        """Like ``of()``, but drops what is not a permission instead of refusing it.

        For a stored set written by an older version, say.
        """
        return cls.of(p for p in permissions if isinstance(p, str) and cls.is_valid(p))

    @staticmethod
    def is_valid(permission: str) -> bool:
        return permission in _VALID

    def allows(self, resource: AccessResource, action: AccessAction) -> bool:
        return self.has(resource.permission(action))

    def has(self, permission: str) -> bool:
        return permission in self._list

    def contains(self, other: "Permissions") -> bool:
        """Whether every permission of ``other`` is in this set."""
        return set(other._list) <= set(self._list)

    def without(self, *resources: AccessResource) -> "Permissions":
        """This set without any permission on ``resources``."""
        prefixes = tuple(f"{resource.value}:" for resource in resources)
        return Permissions(tuple(p for p in self._list if not p.startswith(prefixes)))

    def intersect(self, other: "Permissions") -> "Permissions":
        """The permissions both sets hold."""
        return Permissions(tuple(p for p in self._list if p in other._list))

    def equals(self, other: "Permissions") -> bool:
        return self._list == other._list

    def to_list(self) -> list[str]:
        return list(self._list)
