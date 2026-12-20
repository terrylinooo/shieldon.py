"""Settings edited at run time."""

from collections.abc import Mapping
from typing import Protocol


class SettingsRepository(Protocol):
    """Settings edited at run time, for example in the admin panel.

    They are layered over the static configuration.

    Keys are a letter followed by up to 190 of ``[A-Za-z0-9_.-]``, for
    example ``filters.frequency.per_minute``. Values are None, booleans,
    integers, floats, strings or lists and string-keyed dicts of those; a
    value reads back exactly as it was written. Storing None keeps the key
    with a None value, which is not the same as forgetting it.
    """

    def all(self) -> dict[str, object]:
        """Every stored setting, sorted by key."""

    def get(self, key: str, default: object = None) -> object:
        """One setting, or ``default`` when the key is not stored.

        Raises ValueError when the key is not valid.
        """

    def put(self, values: Mapping[str, object]) -> None:
        """Store several settings at once: either all of them are written or, when one fails, none.

        Raises ValueError when a key or a value is not valid.
        """

    def forget(self, *keys: str) -> None:
        """Remove settings. Forgetting a key that is not stored is not an error.

        Raises ValueError when a key is not valid.
        """
