"""One stage of the pipeline as the Rule components page shows it."""

from dataclasses import dataclass
from typing import final

from shieldon.components.component import Component
from shieldon.enums.stage_source import StageSource
from shieldon.inspection.stage_description import StageDescription


@final
@dataclass(frozen=True, slots=True)
class PipelineEntry:
    """One stage of the pipeline as the Rule components page shows it.

    What it is, where it comes from, and whether it runs. A Python stage
    has its ``stage_class`` (PHP's ``$class``); a component built in the
    panel its ``component``.
    """

    stage: StageDescription
    source: StageSource
    enabled: bool
    stage_class: type | None = None
    component: Component | None = None

    # Compared by value but not hashable: its description holds a mapping.
    __hash__ = None  # type: ignore[assignment]

    def id(self) -> str:
        return self.stage.id

    def switched(self, enabled: bool) -> "PipelineEntry":
        return PipelineEntry(self.stage, self.source, enabled, self.stage_class, self.component)
