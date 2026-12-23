"""One event for the admin panel's audit log."""

from dataclasses import dataclass, field
from typing import final

from shieldon.enums.audit_actor_type import AuditActorType
from shieldon.enums.audit_event import AuditEvent
from shieldon.panel.accounts.account import Account


@final
@dataclass(frozen=True, slots=True)
class AuditActor:
    """Who an entry names (PHP: Audit\\AuditActor): the name is copied, so it outlives a rename."""

    type: AuditActorType
    id: str | None
    name: str

    @classmethod
    def account(cls, account: Account) -> "AuditActor":
        return cls(AuditActorType.ACCOUNT, str(account.id), account.username)

    @classmethod
    def guest(cls) -> "AuditActor":
        return cls(AuditActorType.GUEST, None, "guest")


@final
@dataclass(frozen=True, slots=True)
class AuditRecord:
    """One event for the audit log, as the panel hands it to ``PanelAudit.record()``.

    It never holds a password, a code, a secret or a token: ``after``
    says which second factor passed and how many recovery codes are left,
    ``target`` the username. ``at`` is a Unix timestamp; ``ip`` and
    ``user_agent`` are the request's.
    """

    event: AuditEvent
    actor: AuditActor
    target: str | None
    ip: str | None
    user_agent: str | None
    at: int
    before: dict[str, object] | None = field(default=None)
    after: dict[str, object] | None = field(default=None)
