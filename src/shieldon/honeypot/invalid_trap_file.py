"""A trap file, or one of its traps, that cannot be used."""

from typing import final


@final
class InvalidTrapFile(ValueError):
    """A trap file, or one of its traps, that cannot be used.

    The message says what is wrong; it never quotes more of the file than a
    path.
    """
