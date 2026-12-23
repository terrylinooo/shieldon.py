"""The pipeline as it stands now, as every read of the Rule components page takes it."""

import hashlib
import json
from typing import Final, final

from shieldon.panel.firewall.panel_settings import PanelSettings
from shieldon.panel.firewall.pipeline_catalog import PipelineCatalog
from shieldon.pipeline.pipeline_layout import PipelineLayout
from shieldon.settings.settings import Settings

# The settings the Rule components page stores over the configuration.
KEYS: Final = ("pipeline.order", "pipeline.enabled", "pipeline.disabled")


@final
class PipelineChanges:
    """The pipeline as it stands now (PHP: Inspection\\PipelineChanges, its reading half).

    The settings in force, the layout under them with every stored
    component that fits, and the version a change is to be sent back with.
    Changing the pipeline (its lock, the reset) comes with the stage that
    changes it.
    """

    __slots__ = ("_catalog", "_settings")

    def __init__(self, catalog: PipelineCatalog, settings: PanelSettings) -> None:
        self._catalog = catalog
        self._settings = settings

    def current(self) -> tuple[Settings, PipelineLayout, dict[int, str]]:
        """The settings, the layout, and why each stored component that does not fit is left out."""
        settings = self._settings.load()
        components, broken = self._catalog.components.survey()

        return settings, self._catalog.layout(settings, components), broken

    def version(self, settings: Settings) -> str:
        """A hash of what the Rule components page can change: its settings and every component.

        The page sends it back with a change; one that no longer matches was
        made against a pipeline someone has changed since (409). Opaque: the
        PHP package hashes the same with xxh128.
        """
        stored = {key: settings.strings(key) if settings.is_stored(key) else None for key in KEYS}
        text = json.dumps(stored, separators=(",", ":")) + "|" + self._catalog.components.version()

        return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:32]

    @staticmethod
    def temporary_bans(settings: Settings) -> bool:
        """Whether a challenged visitor is banned for a while (``bans.temporary_seconds`` set)."""
        return settings.nullable_integer("bans.temporary_seconds", 3600) is not None
