"""What sort of stage of the inspection pipeline something is."""

from enum import StrEnum


class StageKind(StrEnum):
    """What sort of stage of the inspection pipeline something is."""

    RULE = "rule"
    FILTER = "filter"
    CUSTOM = "custom"
