"""What the Firewall runs a visitor through."""

from typing import Protocol

from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor


class Pipeline(Protocol):
    """What the Firewall runs a visitor through: an ``InspectionPipeline`` or a ``RunningPipeline``.

    ``RunningPipeline`` (what ``Setup.firewall()`` runs) arranges the
    stages as the panel's Rule components page stored them; an
    ``InspectionPipeline`` built in code runs its stages as given.
    """

    def inspect(self, visitor: Visitor) -> Verdict:
        """The verdict of the first stage that gives one, or the undecided allow."""

    def reset(self, visitor: Visitor) -> None:
        """Reset the counts every Resettable stage keeps for the visitor."""
