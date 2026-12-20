"""What happened to one stage in a dry run of the pipeline (PipelineTrial)."""

from enum import StrEnum


class TrialOutcome(StrEnum):
    """What happened to one stage in a dry run of the pipeline (PipelineTrial)."""

    OFF = "off"
    SKIPPED = "skipped"
    PASSED = "passed"
    DECIDED = "decided"
    NOT_REACHED = "not_reached"
