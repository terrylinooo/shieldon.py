"""Runs stages in order until one returns a verdict."""

from collections.abc import Iterable
from typing import final

from shieldon.inspection.resettable import Resettable
from shieldon.inspection.stage import Stage
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor


@final
class InspectionPipeline:
    """Runs stages in order until one returns a verdict.

    A visitor that passes every stage is allowed, undecided
    (``Verdict.undecided_allow()``): no stage said so.
    """

    def __init__(self, stages: Iterable[Stage] = ()) -> None:
        self._stages: tuple[Stage, ...] = tuple(stages)

    def inspect(self, visitor: Visitor) -> Verdict:
        for stage in self._stages:
            verdict = stage.inspect(visitor)

            if verdict is not None:
                return verdict

        return Verdict.undecided_allow()

    def reset(self, visitor: Visitor) -> None:
        """Reset the counts every Resettable stage keeps for the visitor.

        After they passed a challenge. Other stages are left as they are.
        """
        for stage in self._stages:
            if isinstance(stage, Resettable):
                stage.reset(visitor)
