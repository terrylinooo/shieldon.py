"""One entry of the admin panel's audit log, as it is read back."""

from dataclasses import dataclass
from typing import final

from shieldon.panel.audit.audit_record import AuditActor


@final
@dataclass(frozen=True, slots=True)
class AuditEntry:
    """One entry of the audit log, as ``AuditLog.query()`` gives it (PHP: Audit\\AuditEntry).

    ``event`` is an ``AuditEvent`` value and ``resource`` the part before
    its dot, kept as text so an entry an older or newer version wrote
    still reads. ``created_at`` is a Unix timestamp. It never holds a
    secret: the panel never records one (``AuditRecord``).
    """

    id: int
    actor: AuditActor
    event: str
    resource: str
    target: str | None
    before: dict[str, object] | None
    after: dict[str, object] | None
    ip: str | None
    user_agent: str | None
    created_at: int
