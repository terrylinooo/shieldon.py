"""One step of the inspection pipeline: a rule or a filter."""

from typing import Protocol

from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor


class Stage(Protocol):
    """One step of the inspection pipeline: a rule or a filter.

    Any object with this method is a stage; Shieldon's own subclass the
    Protocol explicitly.
    """

    def inspect(self, visitor: Visitor) -> Verdict | None:
        """Return a verdict to stop the pipeline, or None to hand the visitor to the next stage."""
        ...
