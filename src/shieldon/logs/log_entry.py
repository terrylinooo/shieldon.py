"""One thing the firewall did to one visitor."""

import re
from dataclasses import dataclass
from datetime import datetime
from typing import ClassVar, Final, Self, final

from shieldon import _php
from shieldon.clock.timestamp import Timestamp
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.net.ip_address import IpAddress

# Lone surrogates that are not the bytes ``surrogateescape`` stands in for.
_FOREIGN_SURROGATES: Final = re.compile("[\ud800-\udc7f\udd00-\udfff]")


@final
@dataclass(frozen=True, slots=True, init=False)
class LogEntry:
    """One thing the firewall did to one visitor.

    Text that comes from the request is visitor-controlled: it is made
    valid UTF-8 (the bytes of an invalid sequence, which ``surrogateescape``
    reads as lone surrogates, become U+FFFD, as PHP replaces them) and cut to the
    column sizes every store shares, counted in UTF-8 bytes, so any request
    can be logged. Session ids are never logged.

    ``id`` is assigned by the repository; None before the entry is stored.
    """

    MAX_DETAIL: ClassVar[int] = 255
    MAX_METHOD: ClassVar[int] = 16
    MAX_PATH: ClassVar[int] = 2048
    MAX_USER_AGENT: ClassVar[int] = 512

    ip: str
    action: Action
    reason: Reason | None
    occurred_at: datetime
    detail: str | None
    method: str
    path: str
    user_agent: str
    id: int | None

    def __init__(
        self,
        ip: str,
        action: Action,
        reason: Reason | None,
        occurred_at: datetime,
        detail: str | None = None,
        method: str = "GET",
        path: str = "/",
        user_agent: str = "",
        id: int | None = None,
    ) -> None:
        """Raise ValueError when the IP is not valid."""
        canonical = IpAddress.canonical(ip)
        if canonical is None:
            msg = f'"{ip}" is not a valid IP address.'
            raise ValueError(msg)

        fields = {
            "ip": canonical,
            "action": action,
            "reason": reason,
            "occurred_at": Timestamp.truncate(occurred_at),
            "detail": None if detail is None else _clip(detail, self.MAX_DETAIL),
            "method": _clip(_php.upper(method), self.MAX_METHOD),
            "path": _clip(path, self.MAX_PATH),
            "user_agent": _clip(user_agent, self.MAX_USER_AGENT),
            "id": id,
        }
        for name, value in fields.items():
            object.__setattr__(self, name, value)

    @classmethod
    def from_verdict(cls, visitor: Visitor, verdict: Verdict, occurred_at: datetime) -> Self:
        return cls(
            visitor.ip,
            verdict.action,
            verdict.reason,
            occurred_at,
            verdict.detail,
            visitor.method,
            visitor.path,
            visitor.user_agent,
        )

    def with_id(self, id: int) -> Self:
        return type(self)(
            self.ip,
            self.action,
            self.reason,
            self.occurred_at,
            self.detail,
            self.method,
            self.path,
            self.user_agent,
            id,
        )


def _clip(text: str, limit: int) -> str:
    """Valid UTF-8 of at most ``limit`` bytes, never ending in a cut character."""
    text = _valid_utf8(text)
    encoded = text.encode("utf-8")

    if len(encoded) <= limit:
        return text

    # Dropping the bytes of a cut character leaves the rest as it was.
    return encoded[:limit].decode("utf-8", "ignore")


def _valid_utf8(text: str) -> str:
    """``text`` with each invalid sequence replaced by U+FFFD.

    The stray bytes ``surrogateescape`` kept are decoded again with
    "replace", which, as PHP's ``htmlspecialchars(ENT_SUBSTITUTE)``, puts
    one U+FFFD for each maximal invalid subpart; any other lone surrogate
    becomes one U+FFFD.
    """
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        text = _FOREIGN_SURROGATES.sub("\ufffd", text)
        return text.encode("utf-8", "surrogateescape").decode("utf-8", "replace")

    return text
