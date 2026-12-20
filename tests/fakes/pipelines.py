"""Builds pipeline layouts for the tests, as an integration's catalogue does."""

from collections.abc import Sequence
from typing import final

from shieldon.components.component import Component
from shieldon.components.condition import Condition
from shieldon.enums.component_action import ComponentAction
from shieldon.enums.component_match import ComponentMatch
from shieldon.enums.condition_field import ConditionField
from shieldon.enums.condition_operator import ConditionOperator
from shieldon.enums.stage_source import StageSource
from shieldon.inspection.described_stage import DescribedStage
from shieldon.inspection.stage_description import StageDescription
from shieldon.pipeline.builtin_stages import BuiltinStages
from shieldon.pipeline.pipeline_entry import PipelineEntry
from shieldon.pipeline.pipeline_layout import PipelineLayout


@final
class Pipelines:
    """Builds pipeline layouts for the tests, as an integration's catalogue does."""

    @staticmethod
    def layout(
        configured: Sequence[type | StageDescription],
        components: Sequence[Component] = (),
        order: Sequence[str] | None = None,
        disabled: Sequence[str] = (),
        enabled: Sequence[str] = (),
    ) -> PipelineLayout:
        """``configured`` holds classes, or descriptions of app stages."""
        return PipelineLayout.arrange(
            [Pipelines.entry(stage) for stage in configured],
            [Pipelines.entry(stage) for stage in BuiltinStages.CLASSES],
            [
                PipelineEntry(component.describe(), StageSource.PANEL, False, component=component)
                for component in components
            ],
            order,
            enabled,
            disabled,
        )

    @staticmethod
    def entry(stage: type | StageDescription) -> PipelineEntry:
        if isinstance(stage, StageDescription):
            return PipelineEntry(stage, StageSource.APP, True)

        # A stage describes itself when it subclasses DescribedStage, as PHP's is_a().
        if DescribedStage in stage.__mro__:
            described: type[DescribedStage] = stage
            description = described.describe()
        else:
            description = StageDescription.for_class(stage)

        source = StageSource.BUILTIN if BuiltinStages.is_builtin(stage) else StageSource.APP

        return PipelineEntry(description, source, True, stage)

    @staticmethod
    def component(
        id: int, action: ComponentAction = ComponentAction.DENY, name: str = "Block admin"
    ) -> Component:
        return Component(
            id,
            name,
            "",
            ComponentMatch.ALL,
            action,
            [Condition(ConditionField.PATH, ConditionOperator.PREFIX, "/admin")],
        )
