"""One path vulnerability scanners try, as an administrator writes it."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import ClassVar, Final, final

from shieldon import _php
from shieldon.components.glob import Glob
from shieldon.probes.invalid_probe_pattern import InvalidProbePattern

_SEGMENT: Final = r"[A-Za-z0-9._~!$&'()*+,;=:@-]+"
_SYNTAX: Final = re.compile(rf"(?=.{{2,200}}\Z)(?:/|\*\*/){_SEGMENT}(?:/{_SEGMENT})*/?\Z")
_CONTROL: Final = re.compile(r"[\x00-\x1F\x7F]")


@final
@dataclass(frozen=True, slots=True, init=False)
class ProbePattern:
    """One path vulnerability scanners try, as an administrator writes it.

    - "/wp-login.php": that path, from the root.
    - "/wp-admin/": a trailing "/" takes the path and everything below it.
    - "**/.env": "**/" at the start matches at any depth ("/.env",
      "/api/.env", "/laravel/core/.env").
    - "/*.sql", "**/phpmyadmin*/": "*" stands for any run of characters
      within one segment, none included; it never spans a "/".

    Letter case is ignored. Patterns are compared with paths decoded and
    resolved (``ProbeCatalogue.segments()``), so they hold no "%", "." or
    ".." segment, nor an empty one, nor a segment ending with a dot (a
    path's trailing dots are dropped, so such a pattern would never match).
    A pattern needs at least MIN_LITERAL characters besides "*" and "/", so
    "/*" or "**/*" cannot take every path, and at most MAX_STARS stars.

    No regular expression is built from it: a segment with a star is matched
    by Glob, which never backtracks, and the others by comparing strings. A
    path of n segments costs at most n tries of a pattern of k segments
    ("**/" only), each of k comparisons.

    Build one with ``parse()``. Fields:

    - ``pattern``: the pattern as written, in lower case.
    - ``anywhere``: whether it matches at any depth ("**/" at its start).
    - ``directory``: whether it takes everything below its path too (a
      trailing "/").
    - ``literal``: its first segment without a star, which every path it
      matches has among its segments (ProbeCatalogue indexes it); None when
      each has one.
    """

    # What a pattern may look like (the panel checks it before storing one;
    # parse() checks the rest): "/" or "**/", then segments of letters,
    # digits and the characters a URL path takes besides "%", an optional
    # trailing "/", at most MAX_LENGTH characters.
    SYNTAX: ClassVar[re.Pattern[str]] = _SYNTAX
    MAX_LENGTH: ClassVar[int] = 200
    # The fewest characters besides "*" and "/" a pattern needs.
    MIN_LITERAL: ClassVar[int] = 3
    MAX_STARS: ClassVar[int] = 8

    pattern: str
    anywhere: bool
    directory: bool
    segments: tuple[str, ...]
    literal: str | None

    def __init__(self, pattern: str) -> None:
        """PHP's ``ProbePattern::parse()``.

        Raise InvalidProbePattern when the pattern does not fit the syntax above.
        """
        lower = _php.lower(_php.trim(pattern))

        if _SYNTAX.match(lower) is None:
            msg = (
                f'Probe pattern "{_quote(pattern)}" must start with "/" or "**/" and hold at '
                f'most {self.MAX_LENGTH} characters: letters, digits, "/", "*" and '
                ". _ ~ ! $ & ' ( ) + , ; = : @ -."
            )
            raise InvalidProbePattern(msg)

        anywhere = lower.startswith("**/")
        directory = lower.endswith("/")
        segments = tuple(lower[3 if anywhere else 1 :].strip("/").split("/"))

        for segment in segments:
            if segment in {".", ".."} or "**" in segment:
                msg = (
                    f'Probe pattern "{lower}" may not hold a "." or ".." segment, '
                    'nor "**" but at its start.'
                )
                raise InvalidProbePattern(msg)

            if segment.endswith("."):
                msg = (
                    f'Probe pattern "{lower}" may not end a segment with a dot: paths are '
                    "compared without their trailing dots, so it would never match."
                )
                raise InvalidProbePattern(msg)

        if len(lower.replace("*", "").replace("/", "")) < self.MIN_LITERAL:
            msg = (
                f'Probe pattern "{lower}" needs at least {self.MIN_LITERAL} characters besides '
                '"*" and "/", or it would take almost every path.'
            )
            raise InvalidProbePattern(msg)

        if lower.count("*") - (2 if anywhere else 0) > self.MAX_STARS:
            msg = f'Probe pattern "{lower}" may hold at most {self.MAX_STARS} stars.'
            raise InvalidProbePattern(msg)

        literal = next((segment for segment in segments if "*" not in segment), None)

        object.__setattr__(self, "pattern", lower)
        object.__setattr__(self, "anywhere", anywhere)
        object.__setattr__(self, "directory", directory)
        object.__setattr__(self, "segments", segments)
        object.__setattr__(self, "literal", literal)

    @classmethod
    def parse(cls, pattern: str) -> "ProbePattern":
        """Raise InvalidProbePattern when the pattern does not fit the syntax above."""
        return cls(pattern)

    def matches(self, segments: Sequence[str]) -> bool:
        """Whether the path of ``segments`` (``ProbeCatalogue.segments()``) is this pattern's."""
        size = len(self.segments)
        count = len(segments)

        if count < size or (not self.directory and not self.anywhere and count != size):
            return False

        # Where the pattern's first segment may sit: the root, the one place
        # that ends the path, or (a directory at any depth) anywhere.
        last = count - size

        if not self.anywhere:
            starts: range = range(1)
        elif not self.directory:
            starts = range(last, last + 1)
        else:
            starts = range(last + 1)

        return any(self._matches_at(segments, start) for start in starts)

    def _matches_at(self, segments: Sequence[str], start: int) -> bool:
        for offset, segment in enumerate(self.segments):
            subject = segments[start + offset]

            if "*" in segment:
                if not Glob.matches(segment, subject):
                    return False
            elif segment != subject:
                return False

        return True


def _quote(pattern: str) -> str:
    """The pattern as given, cut short and without control characters, to quote in a message.

    PHP cuts bytes; this cuts at the same byte count but never inside a character.
    """
    clean = _CONTROL.sub("?", pattern)
    data = clean.encode("utf-8", "surrogateescape")

    if len(data) <= 80:
        return clean

    return data[:77].decode("utf-8", "ignore") + "..."
