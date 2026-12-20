"""A probe pattern, or a catalogue of them, that cannot be used."""

from typing import final


@final
class InvalidProbePattern(ValueError):
    """A probe pattern, or a catalogue of them, that cannot be used.

    The message quotes the pattern and says what is wrong with it;
    ``in_exceptions`` says whether it is one of a catalogue's exceptions (or
    their count) rather than of its groups.
    """

    def __init__(self, message: str, in_exceptions: bool = False) -> None:
        super().__init__(message)
        self.in_exceptions = in_exceptions

    def as_exception_error(self) -> "InvalidProbePattern":
        """PHP's ``inExceptions()``: this error, as one of a catalogue's exceptions."""
        if self.in_exceptions:
            return self

        error = InvalidProbePattern(str(self), in_exceptions=True)
        error.__cause__ = self

        return error
