"""An order of the pipeline the order judge refuses."""

from collections.abc import Iterable
from typing import final

from shieldon.pipeline.order_finding import OrderFinding


@final
class PipelineRefused(ValueError):
    """An order of the pipeline the order judge refuses: it holds at least one error.

    ``findings`` has every finding, the warnings too.
    """

    def __init__(self, findings: Iterable[OrderFinding]) -> None:
        self.findings: tuple[OrderFinding, ...] = tuple(findings)
        problems = [
            finding.problem.value + ("" if finding.stage is None else f" ({finding.stage})")
            for finding in self.findings
            if finding.is_error()
        ]
        super().__init__(f"This order of the pipeline is refused: {', '.join(problems)}.")

    def __reduce__(self) -> tuple[type["PipelineRefused"], tuple[tuple[OrderFinding, ...]]]:
        """Pickled with its findings, which ``args`` (the message alone) cannot rebuild it from."""
        return (PipelineRefused, (self.findings,))
