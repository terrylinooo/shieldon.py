"""Where the admin panel's audit events go."""

from typing import Protocol, final

from shieldon.panel.audit.audit_record import AuditRecord


class PanelAudit(Protocol):
    """Where the admin panel's audit events go (PHP: Audit\\AuditTrail).

    The panel records every sign-in and sudo confirmation (with the second
    factor used), every failed password or code, every sign-out and each
    change to an account's password and second factor. Stage P3 brings
    the log the panel shows (``GET /api/audit``); until then a site may
    keep the records with an ``PanelAudit`` of its own.
    """

    def record(self, record: AuditRecord) -> None: ...


@final
class NoAudit:
    """A ``PanelAudit`` that keeps nothing: the default until the audit log arrives."""

    __slots__ = ()

    def record(self, record: AuditRecord) -> None:
        return None
