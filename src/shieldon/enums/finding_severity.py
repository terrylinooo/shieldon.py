"""How serious a finding of the order judge is."""

from enum import StrEnum


class FindingSeverity(StrEnum):
    """How serious a finding of the order judge is."""

    ERROR = "error"
    WARNING = "warning"
