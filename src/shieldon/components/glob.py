"""Matches a string against a pattern where "*" stands for any run of characters."""

from typing import final


@final
class Glob:
    """Matches a string against a pattern where "*" stands for any run of characters.

    Any run includes none; every other character stands for itself. No
    regular expression is involved, so nothing backtracks: the first and
    last pieces are compared in place, and each piece between the stars is
    looked for once with ``str.find()``, leftmost first, which is correct
    for "*" alone. Each search is at worst O(n·m) for a subject of n
    characters and a piece of m, so a match is at worst O(n·p) for a
    pattern of p characters, and one pass in practice.

    Internal: not part of the public API.
    """

    @staticmethod
    def matches(pattern: str, subject: str) -> bool:
        pieces = pattern.split("*")

        if len(pieces) == 1:
            return pattern == subject

        first = pieces[0]
        last = pieces[-1]
        end = len(subject) - len(last)

        if end < len(first) or not subject.startswith(first) or not subject.endswith(last):
            return False

        # The middle pieces must fit between the first piece and the last.
        haystack = subject[:end]
        position = len(first)

        for piece in pieces[1:-1]:
            if piece == "":
                continue

            found = haystack.find(piece, position)

            if found == -1:
                return False

            position = found + len(piece)

        return True
