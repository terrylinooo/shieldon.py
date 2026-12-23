"""A TwoFactorPolicyStore in memory."""

import threading
from collections.abc import Sequence
from typing import final

from shieldon.enums.role import Role


@final
class InMemoryTwoFactorPolicyStore:
    """A ``TwoFactorPolicyStore`` in memory: no role required until ``put()``, lost at exit."""

    __slots__ = ("_lock", "_roles")

    def __init__(self, roles: Sequence[Role] = ()) -> None:
        self._roles = frozenset(roles)
        self._lock = threading.Lock()

    def roles(self) -> list[Role]:
        with self._lock:
            return [role for role in Role if role in self._roles]

    def put(self, roles: Sequence[Role], now: int) -> None:
        with self._lock:
            self._roles = frozenset(roles)
