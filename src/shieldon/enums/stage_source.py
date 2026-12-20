"""Where a stage of the inspection pipeline comes from."""

from enum import StrEnum


class StageSource(StrEnum):
    """Where a stage of the inspection pipeline comes from."""

    BUILTIN = "builtin"
    APP = "app"
    PANEL = "panel"
