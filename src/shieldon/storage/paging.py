"""Bounds for the limit and offset of list methods."""

from typing import Final, final


@final
class Paging:
    """Bounds for the limit and offset of list methods.

    Public API for store implementations (Shieldon's own and third-party
    ones), covered by semantic versioning.
    """

    MAX_LIMIT: Final = 1000

    @staticmethod
    def check(limit: int, offset: int) -> None:
        """PHP's ``Paging::assert()``.

        Raise ValueError when the limit is not between 1 and MAX_LIMIT or the
        offset is negative.
        """
        if limit < 1 or limit > Paging.MAX_LIMIT:
            msg = f"The limit must be between 1 and {Paging.MAX_LIMIT}, {limit} given."
            raise ValueError(msg)

        if offset < 0:
            msg = f"The offset cannot be negative, {offset} given."
            raise ValueError(msg)
