"""The firewall's settings in force, as the panel reads and shows them."""

from collections.abc import Mapping
from typing import Final, final

from shieldon.contracts.settings_repository import SettingsRepository
from shieldon.settings.setting import Setting
from shieldon.settings.settings import Settings
from shieldon.settings.settings_schema import SettingsSchema

# The alert event of an API key's write that waits for approval, which the
# panel adds to the events an alert may be sent for (PHP: AlertNotifier).
APPROVAL_REQUESTED: Final = "approval_requested"


@final
class PanelSettings:
    """The firewall's settings in force, as the panel reads them (PHP: Settings\\SettingsLoader).

    The static configuration (``PanelOptions.static_settings``) with the
    stored settings (``SettingsRepository``) over it, by the schema. The
    store is read on every call: the panel shows what is stored now.
    """

    __slots__ = ("_repository", "_schema", "_static")

    def __init__(
        self,
        static: Mapping[str, object],
        repository: SettingsRepository,
        schema: SettingsSchema | None = None,
    ) -> None:
        self._static = static
        self._repository = repository
        self._schema = with_approvals(schema if schema is not None else SettingsSchema.defaults())

    @property
    def schema(self) -> SettingsSchema:
        return self._schema

    @property
    def repository(self) -> SettingsRepository:
        return self._repository

    def static(self) -> Mapping[str, object]:
        return self._static

    def load(self) -> Settings:
        """The settings in force; ValueError when a value does not fit its setting."""
        return Settings.resolve(self._static, self._repository.all(), self._schema)

    def defaults(self) -> Settings:
        """The settings the configuration alone gives, which forgetting a stored one brings back."""
        return Settings.resolve(self._static, {}, self._schema)


def with_approvals(schema: SettingsSchema) -> SettingsSchema:
    """``schema`` whose alert events take the panel's own: an API key's write waiting for approval.

    As the PHP package extends whichever schema is bound.
    """
    if not schema.has("notifications.events"):
        return schema

    events = schema.setting("notifications.events")

    if APPROVAL_REQUESTED in events.choices:
        return schema

    return schema.with_settings(
        Setting(
            events.key,
            events.type,
            events.min,
            events.max,
            events.pattern,
            (*events.choices, APPROVAL_REQUESTED),
        )
    )


def layered(base: Mapping[str, object], over: Mapping[str, object]) -> dict[str, object]:
    """``over`` merged into ``base``, section by section: a site's configuration over defaults."""
    merged: dict[str, object] = dict(base)

    for key, value in over.items():
        inner = merged.get(key)

        if isinstance(value, Mapping) and isinstance(inner, Mapping):
            merged[key] = layered(inner, value)
        else:
            merged[key] = value

    return merged
