"""A stage that keeps counts per visitor and can start them over."""

from abc import ABC, abstractmethod

from shieldon.inspection.visitor import Visitor


class Resettable(ABC):
    """A stage that keeps counts per visitor and can start them over.

    When a visitor proves to be a person (they pass a challenge), the
    pipeline resets every such stage for them, so the counts that tripped
    the challenge do not trip it again on the next request. Counting goes
    on afterwards: a client that keeps over a limit is challenged again.

    Nominal, as PHP's interface: a stage is Resettable only when it
    subclasses this class, so a stage of yours with an unrelated ``reset()``
    method is never called by the pipeline.
    """

    __slots__ = ()

    @abstractmethod
    def reset(self, visitor: Visitor) -> None:
        """Forget what this stage counted for the visitor in its current windows."""
