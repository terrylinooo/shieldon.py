"""What a catalogue says of a path."""

from dataclasses import dataclass
from typing import final


@final
@dataclass(frozen=True, slots=True)
class ProbeMatch:
    """What a catalogue says of a path (``ProbeCatalogue.find()``).

    - ``path``: the path as compared: decoded, resolved, in lower case.
    - ``group``: the group of the pattern, ``ProbeCatalogue.CUSTOM`` for an
      administrator's own.
    - ``pattern``: the pattern, in lower case.
    - ``exception``: the exception that matches the path too, which wins;
      None when none does.
    """

    path: str
    group: str
    pattern: str
    exception: str | None = None

    def is_probe(self) -> bool:
        """Whether the path counts as a probe: no exception covers it."""
        return self.exception is None
