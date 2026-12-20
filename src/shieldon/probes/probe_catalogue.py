"""The paths vulnerability scanners try, in named groups, compiled once for ProbeRule."""

import re
from collections.abc import Iterable, Mapping
from typing import ClassVar, Final, final

from shieldon import _php
from shieldon.probes.invalid_probe_pattern import InvalidProbePattern
from shieldon.probes.probe_match import ProbeMatch
from shieldon.probes.probe_pattern import ProbePattern

_GROUP_NAME: Final = re.compile(r"[a-z][a-z0-9_]{0,31}")

# The patterns by their literal segment, and those without one.
type _Index = tuple[dict[str, list[int]], list[int]]


@final
class ProbeCatalogue:
    """The paths vulnerability scanners try, in named groups, compiled once for ProbeRule.

    Also the exceptions an administrator made. The groups Shieldon ships are
    ``DefaultCatalogue``'s; a platform passes them, or its own, with the
    administrator's own patterns as the group CUSTOM. A path is a probe when
    a pattern of a group matches it and no exception does.

    Paths are compared as ``segments()`` reads them: decoded once and
    resolved (``Visitor.normalized_path``: no "//", "." or ".." segments), a
    "\\" read as "/" (as IIS does) and resolved again, each segment cut at a
    NUL character, without trailing dots and spaces (as Windows does), in
    lower case. So "/%2eenv", "//.env", "/x/../.env", "/.ENV", "/.env." and
    "/.env%00.txt" are all "/.env". These are the spellings a server on
    Windows, or a file system, reads as the same file; so "/report." is read
    as "/report" too, which is why a pattern may not end a segment with a
    dot.

    Each pattern is indexed by a segment of it without a star
    (``ProbePattern.literal``): a path is compared only with the patterns
    whose segment it has, and with those that have none ("/*.sql",
    "**/phpmyadmin*/"), which every path is compared with (Glob, linear in
    the path's length). A path longer than MAX_PATH bytes is not compared
    (web servers refuse longer request lines by default).
    """

    # The group of the administrator's own patterns.
    CUSTOM: ClassVar[str] = "custom"
    # What a group's name may look like.
    GROUP_NAME: ClassVar[re.Pattern[str]] = _GROUP_NAME
    # The most patterns a catalogue holds, its exceptions apart.
    MAX_PATTERNS: ClassVar[int] = 5000
    MAX_PATH: ClassVar[int] = 8192

    def __init__(
        self,
        groups: Mapping[str, Iterable[object]] | Mapping[object, Iterable[object]],
        exceptions: Iterable[object] = (),
    ) -> None:
        """Compile ``groups`` (patterns by group name, in the order tried) and ``exceptions``.

        Raise InvalidProbePattern when a group's name or a pattern does not
        fit, or there are more than MAX_PATTERNS (with ``in_exceptions`` for
        an exception's).
        """
        patterns: list[ProbePattern] = []
        names: list[str] = []

        for group, entries in groups.items():
            if not isinstance(group, str) or _GROUP_NAME.fullmatch(group) is None:
                msg = (
                    f'"{group}" is not a probe group name: use lower case letters, digits '
                    'and "_", starting with a letter.'
                )
                raise InvalidProbePattern(msg)

            for pattern in entries:
                patterns.append(_pattern(pattern))
                names.append(group)

        if len(patterns) > self.MAX_PATTERNS:
            msg = (
                f"A probe catalogue holds at most {self.MAX_PATTERNS} patterns, "
                f"{len(patterns)} given."
            )
            raise InvalidProbePattern(msg)

        excepted: list[ProbePattern] = []

        for pattern in exceptions:
            try:
                excepted.append(_pattern(pattern))
            except InvalidProbePattern as error:
                raise error.as_exception_error() from error

        if len(excepted) > self.MAX_PATTERNS:
            msg = (
                f"A probe catalogue holds at most {self.MAX_PATTERNS} exceptions, "
                f"{len(excepted)} given."
            )
            raise InvalidProbePattern(msg, in_exceptions=True)

        self._patterns = tuple(patterns)
        self._groups = tuple(names)
        self._index = _index(self._patterns)
        self._exceptions = tuple(excepted)
        self._exception_index = _index(self._exceptions)

    def find(self, path: str) -> ProbeMatch | None:
        """What the catalogue says of a path.

        ``path`` is decoded and resolved, as ``Visitor.normalized_path`` holds
        it. None when no pattern matches it, else the first pattern that does
        (in the order of the groups), with the exception that lets it
        through, if any.
        """
        segments = self.segments(path)

        if not segments:
            return None

        found = _first(self._patterns, self._index, segments)

        if found is None:
            return None

        exception = _first(self._exceptions, self._exception_index, segments)

        return ProbeMatch(
            "/" + "/".join(segments),
            self._groups[found],
            self._patterns[found].pattern,
            None if exception is None else self._exceptions[exception].pattern,
        )

    def is_probe(self, path: str) -> bool:
        """Whether a request for ``path`` is a probe: a pattern matches, and no exception does."""
        found = self.find(path)

        return found is not None and found.is_probe()

    def count(self) -> int:
        """The number of patterns, the exceptions apart."""
        return len(self._patterns)

    @classmethod
    def segments(cls, path: str) -> list[str] | None:
        """A decoded, resolved path as the patterns read it (see the class), by segment.

        None when it is longer than MAX_PATH bytes.
        """
        if len(path.encode("utf-8", "surrogateescape")) > cls.MAX_PATH:
            return None

        segments: list[str] = []

        for raw in path.replace("\\", "/").split("/"):
            segment = raw.split("\0", 1)[0]

            if segment == "..":
                if segments:
                    segments.pop()
                continue

            segment = _php.lower(segment).rstrip(". ")

            if segment != "":
                segments.append(segment)

        return segments


def _pattern(pattern: object) -> ProbePattern:
    if not isinstance(pattern, str):
        msg = f"A probe pattern must be a string, {_php.debug_type(pattern)} given."
        raise InvalidProbePattern(msg)

    return ProbePattern.parse(pattern)


def _index(patterns: tuple[ProbePattern, ...]) -> _Index:
    by_literal: dict[str, list[int]] = {}
    wild: list[int] = []

    for number, pattern in enumerate(patterns):
        if pattern.literal is None:
            wild.append(number)
        else:
            by_literal.setdefault(pattern.literal, []).append(number)

    return by_literal, wild


def _first(patterns: tuple[ProbePattern, ...], index: _Index, segments: list[str]) -> int | None:
    """The index of the first pattern that matches ``segments``, or None."""
    by_literal, wild = index
    candidates = list(wild)

    for segment in dict.fromkeys(segments):
        candidates.extend(by_literal.get(segment, ()))

    for number in sorted(candidates):
        if patterns[number].matches(segments):
            return number

    return None
