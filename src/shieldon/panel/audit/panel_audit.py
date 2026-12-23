"""Where the admin panel's audit events go, and the log that reads them back."""

from typing import Protocol, final

from shieldon.panel.audit.audit_entry import AuditEntry
from shieldon.panel.audit.audit_query import AuditQuery
from shieldon.panel.audit.audit_record import AuditRecord


class PanelAudit(Protocol):
    """Where the admin panel's audit events go (PHP: Audit\\AuditTrail).

    The panel records every sign-in and sudo confirmation (with the second
    factor used), every failed password or code, every sign-out and each
    change to an account's password and second factor. An ``AuditLog``
    also reads them back, for the Audit page (``GET /api/audit``).
    """

    def record(self, record: AuditRecord) -> None: ...


class AuditLog(PanelAudit, Protocol):
    """The audit log: keeps the panel's records and reads them back (PHP: Storage\\AuditStore).

    Each record becomes an entry with the next id, from 1. ``query()``
    gives the entries a query asks for, newest first (by time, then by
    id); ``count()`` how many it matches in all; ``prune()`` deletes the
    entries older than a Unix timestamp and says how many.
    """

    def query(self, query: AuditQuery) -> list[AuditEntry]: ...

    def count(self, query: AuditQuery) -> int: ...

    def prune(self, before: int) -> int: ...


@final
class NoAudit:
    """An ``AuditLog`` that keeps nothing, so the Audit page is always empty."""

    __slots__ = ()

    def record(self, record: AuditRecord) -> None:
        return None

    def query(self, query: AuditQuery) -> list[AuditEntry]:
        return []

    def count(self, query: AuditQuery) -> int:
        return 0

    def prune(self, before: int) -> int:
        return 0
