"""The pipeline the firewall runs: the catalogue's stages as the stored settings arrange them."""

import hashlib
import json
import threading
from dataclasses import dataclass
from typing import final

from shieldon.contracts.pipeline import Pipeline
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.stage import Stage
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.pipeline.pipeline_catalog import PipelineCatalog
from shieldon.pipeline.pipeline_entry import PipelineEntry
from shieldon.pipeline.pipeline_layout import PipelineLayout
from shieldon.pipeline.stage_context import StageContext, StageServices
from shieldon.settings.settings import Settings
from shieldon.settings.settings_loader import SettingsLoader


@final
@dataclass(frozen=True, slots=True)
class PipelineState:
    """The pipeline in force: its version, the settings and layout it was built under, its stages.

    ``version`` is a hash of every stored setting and of the components
    switched on; the stages are rebuilt when it changes, and reused while
    it does not.
    """

    version: str
    settings: Settings
    layout: PipelineLayout
    pipeline: InspectionPipeline

    def stages(self) -> list[str]:
        """The ids of the stages that run, in order."""
        return [entry.id() for entry in self.layout.enabled()]


@final
class RunningPipeline:
    """The pipeline the firewall runs (PHP: the ``InspectionPipeline`` its container builds).

    On every request it reads the stored settings (and, when one is
    switched on, the components) and runs the stages of
    ``PipelineCatalog.running()`` under them: the order and the switches
    the Rule components page stored, the components it switched on, each
    stage built from the settings in force. So a change the panel stores
    is in force on the next request, in every process that shares the
    store, without a restart.

    The stages are built only when that state changes (``PipelineState.version``:
    the stored settings and the components switched on), then reused; a
    stage switched off is never built. Safe to share between threads: one
    thread builds a new version while the others keep running the last.

    It is a ``Pipeline`` (``inspect()``, ``reset()``), what ``Firewall``,
    ``ResolveChallenge`` and ``ResetCounters`` take. ``Setup.firewall()``
    runs one; the panel reads its catalogue and settings, so the pages show
    what the firewall runs, and its tester builds stages as it does.
    """

    __slots__ = ("_catalog", "_instead", "_lock", "_resolved", "_services", "_settings", "_state")

    def __init__(
        self, catalog: PipelineCatalog, settings: SettingsLoader, services: StageServices
    ) -> None:
        self._catalog = catalog
        self._settings = settings
        self._services = services
        self._lock = threading.Lock()
        self._state: PipelineState | None = None
        # The stored settings as last read, and the Settings resolved from them.
        self._resolved: tuple[str, Settings] | None = None
        # The pipeline built in code the last Setup.firewall() call runs instead, if any.
        self._instead: Pipeline | None = None

    @property
    def catalog(self) -> PipelineCatalog:
        return self._catalog

    @property
    def settings(self) -> SettingsLoader:
        return self._settings

    @property
    def services(self) -> StageServices:
        return self._services

    @property
    def bypassed(self) -> bool:
        """Whether the last ``Setup.firewall()`` of this process ran a pipeline built in code."""
        return self._instead is not None

    @property
    def instead(self) -> Pipeline | None:
        """The pipeline built in code the last ``Setup.firewall()`` call runs, or None."""
        return self._instead

    def bypass(self, pipeline: Pipeline | None) -> None:
        """Say the firewall runs ``pipeline`` (built in code) instead of this one; None: this one.

        ``Setup.firewall()`` calls it on every call, so the last call made
        in this process counts: the System page served by this process
        then warns that the switches and the order stored in the panel do
        not apply, and ``Setup.resolve_challenge()`` resets the counts of
        ``pipeline``. Nothing is stored, so another process cannot see it,
        and a ``Firewall`` built by hand never calls it.
        """
        self._instead = None if pipeline is self else pipeline

    def inspect(self, visitor: Visitor) -> Verdict:
        return self.current().pipeline.inspect(visitor)

    def reset(self, visitor: Visitor) -> None:
        """Reset the counts every Resettable stage in force keeps for the visitor."""
        self.current().pipeline.reset(visitor)

    def current(self) -> PipelineState:
        """The pipeline in force now: the last one built, or a new one when the state changed.

        Raises ValueError (InvalidSetting) when a stored setting does not
        fit, InvalidComponent when a component switched on does not, and
        whatever building a stage raises.
        """
        text, settings = self._now()
        components = self._catalog.switched_on(settings)
        version = _version(
            text, _canonical([[component.id, component.to_dict()] for component in components])
        )
        state = self._state

        if state is not None and state.version == version:
            return state

        with self._lock:
            state = self._state

            if state is not None and state.version == version:
                return state

            layout = self._catalog.layout(settings, components)
            context = self._services.context(settings, layout)
            built = InspectionPipeline(
                [self._catalog.build(entry, context) for entry in layout.enabled()]
            )
            state = PipelineState(version, settings, layout, built)
            self._state = state

        return state

    def settings_now(self) -> Settings:
        """The settings in force now: the stored ones read again, resolved once per change.

        What the pieces around the stages read on a request (the
        temporary bans, the pages, the CAPTCHA driver, the alerts), so a
        change the panel stores is in force on the next request as the
        stages' are. Raises ValueError (InvalidSetting) when a stored
        setting does not fit.
        """
        return self._now()[1]

    def _now(self) -> tuple[str, Settings]:
        stored = self._settings.repository.all()
        text = _canonical(stored)
        resolved = self._resolved

        if resolved is not None and resolved[0] == text:
            return resolved

        resolved = (text, self._settings.resolve(stored))
        self._resolved = resolved

        return resolved

    def layout(self, settings: Settings | None = None) -> PipelineLayout:
        """The layout the firewall runs under ``settings`` (those in force by default).

        Nothing is built: what the dashboard lists.
        """
        return self._catalog.running(self._settings.load() if settings is None else settings)

    def context(self, settings: Settings, layout: PipelineLayout) -> StageContext:
        """What a stage of ``layout`` is built with under ``settings``."""
        return self._services.context(settings, layout)

    def build(self, entry: PipelineEntry, settings: Settings, layout: PipelineLayout) -> Stage:
        """One stage as the firewall builds it in ``layout``: what the panel's tester runs."""
        return self._catalog.build(entry, self.context(settings, layout))


def _canonical(value: object) -> str:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=repr
    )


def _version(settings: str, components: str) -> str:
    text = f"{settings}|{components}"

    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:32]
