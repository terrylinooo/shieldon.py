"""An account change the rules refuse."""

from typing import final


@final
class AccountError(ValueError):
    """An account change the rules refuse (PHP: AccountException), with the input it is about.

    ``field`` is the input to show the message next to: ``username``,
    ``name``, ``password``, ``role`` or ``account``.
    """

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field
