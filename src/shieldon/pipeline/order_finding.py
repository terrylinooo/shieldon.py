"""One thing the order judge found."""

from dataclasses import dataclass
from typing import final

from shieldon.enums.finding_severity import FindingSeverity
from shieldon.enums.order_problem import OrderProblem


@final
@dataclass(frozen=True, slots=True)
class OrderFinding:
    """One thing the order judge found.

    The problem, the stage it is about and, when another stage causes it,
    that one (``other``).
    """

    problem: OrderProblem
    stage: str | None = None
    other: str | None = None

    def severity(self) -> FindingSeverity:
        return self.problem.severity()

    def is_error(self) -> bool:
        return self.severity() is FindingSeverity.ERROR
