"""Hands the panel's events to its PanelAudit, with the request's address and time."""

from typing import final

from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.clock import Clock
from shieldon.enums.audit_event import AuditEvent
from shieldon.panel.audit.audit_record import AuditActor, AuditRecord
from shieldon.panel.audit.panel_audit import PanelAudit
from shieldon.panel.call import PanelCall


@final
class Auditor:
    """Hands the panel's events to its ``PanelAudit`` (PHP: Audit\\AuditTrail).

    Each record carries the request's client address and ``User-Agent``
    and the clock's time. A failure of the audit's store is the store's:
    the panel does not catch it.
    """

    __slots__ = ("_audit", "_clock")

    def __init__(self, audit: PanelAudit, clock: Clock) -> None:
        self._audit = audit
        self._clock = clock

    def record(
        self,
        call: PanelCall,
        event: AuditEvent,
        actor: AuditActor,
        target: str | None = None,
        *,
        after: dict[str, object] | None = None,
    ) -> None:
        self._audit.record(
            AuditRecord(
                event=event,
                actor=actor,
                target=target,
                ip=call.request.client_ip or None,
                user_agent=call.request.header("user-agent"),
                at=Timestamp.of(self._clock.now()),
                after=after,
            )
        )
