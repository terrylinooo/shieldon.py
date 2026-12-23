"""The stages the pipeline can run, and the layout the stored settings give them."""

from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Final, final

from shieldon.components.component import Component
from shieldon.components.component_stage import ComponentStage
from shieldon.contracts.component_repository import ComponentRepository
from shieldon.enums.stage_source import StageSource
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.rules.header_rule import HeaderRule
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.rules.trusted_bot_rule import TrustedBotRule
from shieldon.inspection.rules.user_agent_rule import UserAgentRule
from shieldon.inspection.stage import Stage
from shieldon.inspection.stage_description import StageDescription
from shieldon.pipeline.builtin_stages import BuiltinStages
from shieldon.pipeline.pipeline_entry import PipelineEntry
from shieldon.pipeline.pipeline_layout import PipelineLayout
from shieldon.pipeline.stage_context import StageContext
from shieldon.pipeline.stage_factory import StageFactory
from shieldon.settings.settings import Settings

# How an app builds one of its stages, or one of Shieldon's in its own way.
StageMaker = Callable[[StageContext], Stage]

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
    """Which stages the pipeline can run, and in which order (PHP: Inspection\\PipelineCatalog).

    The one catalogue the firewall (``RunningPipeline``) and every page of
    the panel read:

    - ``stages``: the app's stages in their default order (PHP's
      ``shieldon.stages``), each the id of one of Shieldon's own stages
      (``"frequency"``), a stage class, or a stage built already. They run
      switched on unless the Rule components page switched them off.
      ``DEFAULT_STAGES`` is the PHP package's list.
    - Shieldon's own stages the list leaves out are offered too, switched
      off, where ``PipelineLayout`` puts them.
    - ``components``: the components built in the panel, each switched off
      until ``pipeline.enabled`` names it.
    - ``factories``: how to build a stage, by its id, called with the
      ``StageContext`` (the settings in force, the layout, the firewall's
      stores) only when the stage is switched on; or a stage built already.
      Shieldon builds its own stages from the settings (``StageFactory``)
      unless a factory is given under their id; an app's stage class with
      no factory is called with no argument.

    Nothing here builds a stage until ``build()``: a stage is described by
    its class (``describe()`` is a classmethod), so a stage switched off
    never runs its constructor nor its factory.

    Raises ValueError when a stage is not one, an id is not one of
    Shieldon's, two classes describe themselves with one id, or a factory
    names no stage.
    """

    __slots__ = ("_classes", "_components", "_makers")

    def __init__(
        self,
        stages: Iterable[str | type | Stage],
        components: ComponentRepository,
        factories: Mapping[str, StageMaker | Stage] | None = None,
    ) -> None:
        if isinstance(stages, str):
            msg = "The stages must be a list, not one string."
            raise TypeError(msg)

        classes: list[type] = []
        makers: dict[str, Callable[[StageContext], Stage] | Stage] = {}

        for given in stages:
            cls = _stage_class(given)
            classes.append(cls)

            if not isinstance(given, str | type):
                makers[describe(cls).id] = given

        _assert_distinct([*classes, *BuiltinStages.CLASSES])
        known = {describe(cls).id for cls in [*classes, *BuiltinStages.CLASSES]}

        for id, maker in (factories or {}).items():
            if id not in known:
                msg = (
                    f'factories: "{id}" is not the id of a stage of the pipeline; give the '
                    "stage in the stages too, or use one of Shieldon's own ids "
                    f"({', '.join(sorted(_builtin_ids()))})."
                )
                raise ValueError(msg)

            if not _is_stage(maker) and not callable(maker):
                msg = f'factories: "{id}" must be a function of the StageContext, or a stage.'
                raise ValueError(msg)

            makers[id] = maker

        self._classes = tuple(classes)
        self._components = components
        self._makers = makers

    @property
    def components(self) -> ComponentRepository:
        return self._components

    def classes(self) -> list[type]:
        """The configured stage classes, in their default order (a class given twice once)."""
        return list(dict.fromkeys(self._classes))

    def layout(
        self, settings: Settings, components: Sequence[Component] | None = None
    ) -> PipelineLayout:
        """The pipeline as the stored settings arrange it, every stored component listed.

        ``components`` replaces the stored components (to judge a change
        before it is stored, or to list only those switched on); without
        it, every stored component that fits (``ComponentRepository.survey()``),
        so one edited by hand never hides the pipeline. ValueError
        (InvalidSetting) when a stored switch is not a list of ids.
        """
        panel = self._components.survey()[0] if components is None else components

        return PipelineLayout.arrange(
            [self._entry(stage) for stage in self._classes],
            [self._entry(stage) for stage in BuiltinStages.CLASSES],
            [
                PipelineEntry(component.describe(), StageSource.PANEL, False, component=component)
                for component in panel
            ],
            settings.strings("pipeline.order") if settings.is_stored("pipeline.order") else None,
            settings.strings("pipeline.enabled"),
            settings.strings("pipeline.disabled"),
        )

    def running(self, settings: Settings) -> PipelineLayout:
        """The layout the firewall runs: only the components switched on are read.

        The same stages switched on as ``layout()``. A component starts
        switched off and runs only once ``pipeline.enabled`` names it, so a
        site that runs none reads nothing for them on a request. Raises
        InvalidComponent when a component switched on does not fit.
        """
        return self.layout(settings, self.switched_on(settings))

    def switched_on(self, settings: Settings) -> list[Component]:
        """The stored components the stored switches turn on."""
        ids = self.components_on(settings)

        return [] if not ids else self._components.only(ids)

    @staticmethod
    def components_on(settings: Settings) -> list[int]:
        """The ids of the components the stored switches turn on."""
        off = set(settings.strings("pipeline.disabled"))
        ids: list[int] = []

        for stage_id in settings.strings("pipeline.enabled"):
            id = Component.id_of(stage_id)

            if id is not None and stage_id not in off:
                ids.append(id)

        return ids

    def stage_of(self, key: str) -> str | None:
        """The id of the stage whose option the setting ``key`` is; None for the others."""
        for stage in (*self._classes, *BuiltinStages.CLASSES):
            description = describe(stage)

            if any(key.startswith(prefix) for prefix in description.settings):
                return description.id

        return None

    def build(self, entry: PipelineEntry, context: StageContext) -> Stage:
        """The stage of ``entry``, as it runs in ``context.layout`` under ``context.settings``.

        A component runs as a ``ComponentStage``; a stage with a factory is
        made by it (or is the stage given); one of Shieldon's own is built
        from the settings (``StageFactory``); an app's class is called with
        no argument. TypeError when what a factory returns is not a stage,
        ValueError for an entry with neither a class nor a component.
        """
        if entry.component is not None:
            return ComponentStage(entry.component)

        stage = entry.stage_class

        if stage is None:
            msg = f"{entry.id()} is neither a component nor a stage class."
            raise ValueError(msg)

        maker = self._makers.get(entry.id())

        if maker is None:
            built: object = (
                StageFactory(context).build(stage) if BuiltinStages.is_builtin(stage) else stage()
            )
        elif _is_stage(maker):
            built = maker
        else:
            built = maker(context)  # type: ignore[operator]

        if not _is_stage(built):
            msg = (
                f'The stage "{entry.id()}" was built as {type(built).__name__}, '
                "which has no inspect() method."
            )
            raise TypeError(msg)

        return built  # type: ignore[return-value]

    def _entry(self, stage: type) -> PipelineEntry:
        source = StageSource.BUILTIN if BuiltinStages.is_builtin(stage) else StageSource.APP

        return PipelineEntry(describe(stage), source, True, stage_class=stage)


def describe(stage: type) -> StageDescription:
    """What is known of a stage class: its own description, or its class name.

    ValueError when a description's id does not fit ``StageDescription.ID``.
    """
    describer = getattr(stage, "describe", None)

    if callable(describer):
        description = describer()

        if isinstance(description, StageDescription):
            if StageDescription.ID.fullmatch(description.id) is None:
                msg = (
                    f'{stage.__qualname__}.describe() gives the id "{description.id}"; use lower '
                    'case letters, digits, "_", "." and "-", starting with a letter.'
                )
                raise ValueError(msg)

            return description

    return StageDescription.for_class(stage)


def stage_name(entry: PipelineEntry) -> str:
    """A stage as the dashboard names it: its class's name, or a component's id."""
    stage = entry.stage_class

    return entry.id() if stage is None else StageDescription.short_name(stage.__qualname__)


def _builtin_ids() -> set[str]:
    return {describe(stage).id for stage in BuiltinStages.CLASSES}


def _is_stage(value: object) -> bool:
    """Whether ``value`` is a stage built already: anything with an ``inspect()`` method."""
    return not isinstance(value, type) and callable(getattr(value, "inspect", None))


def _stage_class(given: object) -> type:
    """The class of a stage given by id, class or instance."""
    if isinstance(given, str):
        for stage in BuiltinStages.CLASSES:
            if describe(stage).id == given:
                return stage

        msg = (
            f'"{given}" is not one of Shieldon\'s own stages '
            f"({', '.join(sorted(_builtin_ids()))}); give an app's stage as its class "
            "or as a stage built already."
        )
        raise ValueError(msg)

    if isinstance(given, type):
        if not callable(getattr(given, "inspect", None)):
            msg = f"{given.__qualname__} is not a stage: it has no inspect() method."
            raise ValueError(msg)

        return given

    if _is_stage(given):
        return type(given)

    msg = f"{type(given).__name__} is not a stage, a stage class or the id of one."
    raise ValueError(msg)


def _assert_distinct(classes: Sequence[type]) -> None:
    """Two classes must not share an id, or the stored order could not tell them apart.

    A class listed twice is fine: it runs once.
    """
    seen: dict[str, type] = {}

    for cls in classes:
        id = describe(cls).id
        other = seen.get(id)

        if other is not None and other is not cls:
            msg = (
                f'{other.__qualname__} and {cls.__qualname__} both describe themselves as "{id}"; '
                "give each its own id, or build Shieldon's own stage your way with a factory "
                "under its id."
            )
            raise ValueError(msg)

        seen[id] = cls
