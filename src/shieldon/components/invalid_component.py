"""A component definition that does not fit."""

from typing import final


@final
class InvalidComponent(ValueError):
    """A component definition that does not fit.

    With the field at fault ("name", "conditions.2.value") when there is
    one, so a form can show the message next to it.
    """

    def __init__(self, message: str, field: str | None = None) -> None:
        super().__init__(message)
        self.field = field

    def __reduce__(self) -> tuple[type["InvalidComponent"], tuple[str, str | None]]:
        """Pickled with its field, not from ``args`` (the message alone)."""
        return (InvalidComponent, (str(self), self.field))

    def under(self, prefix: str) -> "InvalidComponent":
        """The same message, its field put under ``prefix`` ("conditions.2")."""
        error = InvalidComponent(
            str(self), prefix if self.field is None else f"{prefix}.{self.field}"
        )
        error.__cause__ = self
        return error
