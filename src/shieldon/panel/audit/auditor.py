"""Hands the panel's events to its PanelAudit, with the request's address and time."""

import logging
from typing import Final, final

from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.clock import Clock
from shieldon.enums.audit_event import AuditEvent
from shieldon.panel.audit.audit_record import AuditActor, AuditRecord
from shieldon.panel.audit.panel_audit import PanelAudit
from shieldon.panel.call import PanelCall

# PHP's report() through the ExceptionHandler: with no logging configured,
# Python's last-resort handler writes these errors to stderr.
LOGGER: Final = logging.getLogger("shieldon.panel")


@final
class Auditor:
    """Hands the panel's events to its ``PanelAudit`` (PHP: Audit\\AuditTrail).

    Each record carries the request's client address and ``User-Agent``
    and the clock's time. A store that fails to write one is reported to
    the ``shieldon.panel`` logger at ERROR level and never fails the request
    (PHP: ``AuditTrail::write`` reports a ``Throwable``): a site that has
    not run ``shieldon migrate`` since ``panel_audit`` came still signs in.
    The log names the event and the error's class only, never the record
    or the error's message, which a driver may fill with the values bound.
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
        before: dict[str, object] | None = None,
        after: dict[str, object] | None = None,
    ) -> None:
        record = AuditRecord(
            event=event,
            actor=actor,
            target=target,
            ip=call.request.client_ip or None,
            user_agent=call.request.header("user-agent"),
            at=Timestamp.of(self._clock.now()),
            before=before,
            after=after,
        )

        try:
            self._audit.record(record)
        except Exception as error:  # reported, as PHP's AuditTrail does
            LOGGER.error(
                "Shieldon's panel could not write %s to its audit log: %s",
                event.value,
                type(error).__name__,
            )
