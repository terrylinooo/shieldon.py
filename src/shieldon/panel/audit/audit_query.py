"""Which entries of the audit log to read, newest first."""

from dataclasses import dataclass
from typing import final


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class AuditQuery:
    """Which entries of the audit log to read, newest first (PHP: Audit\\AuditQuery).

    - ``actor``: part of the name an entry was recorded under, in any case.
    - ``resource`` and ``event``: an ``AuditEvent``'s resource and value.
    - ``since`` (inclusive) and ``until`` (exclusive): Unix timestamps.
    - ``limit`` entries from ``offset``.
    """

    actor: str | None = None
    resource: str | None = None
    event: str | None = None
    since: int | None = None
    until: int | None = None
    limit: int = 25
    offset: int = 0
