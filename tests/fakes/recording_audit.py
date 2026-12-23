"""An AuditLog for tests: keeps every record, in order, and reads them back."""

from typing import final

from shieldon.panel.audit.audit_entry import AuditEntry
from shieldon.panel.audit.audit_query import AuditQuery
from shieldon.panel.audit.audit_record import AuditRecord
from shieldon.panel.audit.in_memory_audit_log import InMemoryAuditLog


@final
class RecordingAudit:
    """An ``AuditLog`` that also keeps every record it is handed, in order."""

    def __init__(self) -> None:
        self.records: list[AuditRecord] = []
        self._log = InMemoryAuditLog()

    def record(self, record: AuditRecord) -> None:
        self.records.append(record)
        self._log.record(record)

    def query(self, query: AuditQuery) -> list[AuditEntry]:
        return self._log.query(query)

    def count(self, query: AuditQuery) -> int:
        return self._log.count(query)

    def prune(self, before: int) -> int:
        return self._log.prune(before)

    def events(self) -> list[str]:
        return [record.event.value for record in self.records]
