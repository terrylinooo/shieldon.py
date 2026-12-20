"""One decoy URL."""

import re
from dataclasses import dataclass
from typing import ClassVar, Final, final

from shieldon import _php
from shieldon.honeypot.invalid_trap_file import InvalidTrapFile

_PATH: Final = re.compile(r"(?:/[A-Za-z0-9_][A-Za-z0-9._~-]*){2,12}")
_FAMILY: Final = re.compile(r"[a-z0-9][a-z0-9-]{0,31}")
_NAME: Final = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]{0,63}")


@final
@dataclass(frozen=True, slots=True)
class Trap:
    """One decoy URL: a path no person ever asks for, which only the site's scripts mention.

    - ``path``: the path as the scripts carry it, from the site's root.
    - ``family``: the keyword it was made for ("paypal", "invoice"), so the
      front-end build can dress it up to fit.
    - ``name``: a JavaScript identifier the build may give it
      ("paypalCaptureUrl"); the build makes it unique in each file.

    A path is two to twelve segments of letters, digits, ".", "_", "~" and
    "-", each starting with a letter, a digit or "_": no "." or ".." segment,
    no "//", no trailing "/", no query and nothing to decode, so it reads
    the same to every router and to RequestPath. Letter case does not count
    when a request is matched (``TrapSet.match()``).
    """

    PATH: ClassVar[re.Pattern[str]] = _PATH
    MAX_PATH: ClassVar[int] = 200
    FAMILY: ClassVar[re.Pattern[str]] = _FAMILY
    NAME: ClassVar[re.Pattern[str]] = _NAME

    path: str
    family: str
    name: str

    def __post_init__(self) -> None:
        """Raise InvalidTrapFile when the path, the family or the name does not fit."""
        if len(self.path) > self.MAX_PATH or _PATH.fullmatch(self.path) is None:
            msg = (
                f'"{self.path}" is not a trap path: give two to twelve segments of letters, '
                'digits, ".", "_", "~" and "-", each starting with a letter, a digit or "_", '
                f"at most {self.MAX_PATH} characters in all."
            )
            raise InvalidTrapFile(msg)

        if _FAMILY.fullmatch(self.family) is None:
            msg = (
                f'The trap "{self.path}" has the family "{self.family}"; use lower case letters, '
                'digits and "-".'
            )
            raise InvalidTrapFile(msg)

        if _NAME.fullmatch(self.name) is None:
            msg = (
                f'The trap "{self.path}" has the name "{self.name}", which is not a JavaScript '
                "identifier."
            )
            raise InvalidTrapFile(msg)

    def key(self) -> str:
        """The key requests are matched by: the path in lower case."""
        return _php.lower(self.path)

    def to_dict(self) -> dict[str, str]:
        return {"path": self.path, "family": self.family, "name": self.name}
