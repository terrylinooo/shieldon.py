"""Case-insensitive substring lists shared by the rules."""

from collections.abc import Iterable
from typing import final

from shieldon import _php


@final
class Fragments:
    """Case-insensitive substring lists shared by the rules.

    Letter case is ignored for ASCII letters only, as PHP's ``stripos()``
    does. Internal: not part of the public API.
    """

    @staticmethod
    def of(fragments: Iterable[object], what: str) -> tuple[str, ...]:
        """PHP's ``Fragments::from()``.

        Raise ValueError when a fragment is not a non-blank string, and
        TypeError when ``fragments`` is a single string rather than a list.
        """
        if isinstance(fragments, str | bytes):
            msg = f"The {what} fragments must be a list of strings, not one string."
            raise TypeError(msg)

        listed: list[str] = []

        for fragment in fragments:
            if not isinstance(fragment, str) or _php.trim(fragment) == "":
                msg = f"Every {what} fragment must be a non-blank string."
                raise ValueError(msg)

            listed.append(fragment)

        return tuple(listed)

    @staticmethod
    def find(subject: str, fragments: Iterable[str]) -> str | None:
        """The first fragment found in ``subject``, or None."""
        haystack = _php.lower(subject)

        for fragment in fragments:
            if _php.lower(fragment) in haystack:
                return fragment

        return None
