"""A PanelAudit for tests: keeps every record, in order."""

from typing import final

from shieldon.panel.audit.audit_record import AuditRecord


@final
class RecordingAudit:
    """A ``PanelAudit`` that keeps every record it is handed, in order."""

    def __init__(self) -> None:
        self.records: list[AuditRecord] = []

    def record(self, record: AuditRecord) -> None:
        self.records.append(record)

    def events(self) -> list[str]:
        return [record.event.value for record in self.records]
