"""The stages the panel knows, and the pipeline they make with the stored settings."""

from collections.abc import Sequence
from typing import Final, final

from shieldon.enums.stage_source import StageSource
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.rules.header_rule import HeaderRule
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.rules.trusted_bot_rule import TrustedBotRule
from shieldon.inspection.rules.user_agent_rule import UserAgentRule
from shieldon.inspection.stage_description import StageDescription
from shieldon.pipeline.builtin_stages import BuiltinStages
from shieldon.pipeline.pipeline_entry import PipelineEntry
from shieldon.pipeline.pipeline_layout import PipelineLayout
from shieldon.settings.settings import Settings

# The stages the PHP package's config/shieldon.php runs ("stages"), in its
# order: the RdnsRule and the filters but the frequency's are left out.
DEFAULT_STAGES: Final[tuple[type, ...]] = (
    IpRule,
    RuleListRule,
    TrustedBotRule,
    HoneypotRule,
    ProbeRule,
    UserAgentRule,
    HeaderRule,
    FrequencyFilter,
)


@final
class PipelineCatalog:
    """The stages the panel knows, and their pipeline (PHP: Inspection\\PipelineCatalog).

    ``stages`` are the stage classes the site runs, in its order
    (``PanelOptions.stages``); every built-in stage is offered too, as
    ``PipelineLayout`` arranges them. This port has no components built in
    the panel yet: a stored order that names one leaves it out
    (``PipelineLayout.unknown``).
    """

    __slots__ = ("_stages",)

    def __init__(self, stages: Sequence[type]) -> None:
        self._stages = tuple(stages)

    def layout(self, settings: Settings) -> PipelineLayout:
        """The pipeline as the stored settings arrange it.

        ValueError (InvalidSetting) when a stored switch is not a list of ids.
        """
        return PipelineLayout.arrange(
            [self._entry(stage) for stage in self._stages],
            [self._entry(stage) for stage in BuiltinStages.CLASSES],
            [],
            settings.strings("pipeline.order") if settings.is_stored("pipeline.order") else None,
            settings.strings("pipeline.enabled"),
            settings.strings("pipeline.disabled"),
        )

    def stage_of(self, key: str) -> str | None:
        """The id of the stage whose option the setting ``key`` is; None for the others."""
        for stage in (*self._stages, *BuiltinStages.CLASSES):
            description = describe(stage)

            if any(key.startswith(prefix) for prefix in description.settings):
                return description.id

        return None

    def _entry(self, stage: type) -> PipelineEntry:
        source = StageSource.BUILTIN if BuiltinStages.is_builtin(stage) else StageSource.APP

        return PipelineEntry(describe(stage), source, True, stage_class=stage)


def describe(stage: type) -> StageDescription:
    """What is known of a stage class: its own description, or its class name."""
    describer = getattr(stage, "describe", None)

    if callable(describer):
        description = describer()

        if isinstance(description, StageDescription):
            return description

    return StageDescription.for_class(stage)


def stage_name(entry: PipelineEntry) -> str:
    """A stage as the dashboard names it: its class's name, or a component's id."""
    stage = entry.stage_class

    return entry.id() if stage is None else StageDescription.short_name(stage.__qualname__)
