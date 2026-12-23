"""The System page's health checks, in the order they ran."""

from dataclasses import dataclass
from typing import final

from shieldon.enums.health_status import HealthStatus


@final
@dataclass(frozen=True, slots=True)
class HealthCheck:
    """One check: what it looked at (empty: more on the check before), how, what it found."""

    label: str
    status: HealthStatus
    detail: str

    def to_json(self) -> dict[str, str]:
        return {"label": self.label, "status": self.status.value, "detail": self.detail}


@final
class HealthReport:
    """The System page's health checks, in the order they ran (PHP: System\\HealthReport)."""

    __slots__ = ("_checks",)

    def __init__(self) -> None:
        self._checks: list[HealthCheck] = []

    def add(self, label: str, status: HealthStatus, detail: str) -> None:
        self._checks.append(HealthCheck(label, status, detail))

    def checks(self) -> list[HealthCheck]:
        return list(self._checks)

    def counts(self) -> dict[str, int]:
        """How many checks came out each way, every status named."""
        counts = dict.fromkeys((status.value for status in HealthStatus), 0)

        for check in self._checks:
            counts[check.status.value] += 1

        return counts
