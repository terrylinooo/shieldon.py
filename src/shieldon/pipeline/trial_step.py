"""What one stage did in a dry run of the pipeline."""

from dataclasses import dataclass
from typing import final

from shieldon.enums.trial_outcome import TrialOutcome
from shieldon.inspection.verdict import Verdict


@final
@dataclass(frozen=True, slots=True)
class TrialStep:
    """What one stage did in a dry run of the pipeline."""

    stage: str
    outcome: TrialOutcome
    verdict: Verdict | None = None

    # Compared by value but not hashable: a verdict holds a mapping.
    __hash__ = None  # type: ignore[assignment]
