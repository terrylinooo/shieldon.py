"""An administrator changes settings at run time."""

from collections.abc import Callable, Mapping, Sequence
from typing import final

from shieldon.contracts.event_dispatcher import EventDispatcherInterface
from shieldon.contracts.secret_box import SecretBox
from shieldon.contracts.settings_repository import SettingsRepository
from shieldon.enums.setting_type import SettingType
from shieldon.events.settings_updated import SettingsUpdated
from shieldon.settings.invalid_setting import InvalidSetting
from shieldon.settings.settings import Settings
from shieldon.settings.settings_schema import SettingsSchema

type SettingsCheck = Callable[[Settings, list[str]], None]


@final
class UpdateSettings:
    """An administrator changes settings at run time (the panel's settings page).

    Only keys of the schema are accepted, each normalized to its type, and
    the result is resolved over the static configuration before anything is
    written, so a value that would break the firewall on the next request (a
    range typed wrong, escalation windows the wrong way round) is refused
    here instead. What only the application can tell, such as whether the
    CAPTCHA driver named exists and has its keys, is left to ``check``.
    Forgetting a key brings its static value back.

    A credential (``SettingType.SECRET``) is stored sealed by ``secrets``,
    never in clear: without a SecretBox it is refused. The settings returned
    and given to ``check`` hold it sealed too; ``Settings.secret()`` opens it.
    """

    __slots__ = ("_check", "_events", "_schema", "_secrets", "_settings", "_static")

    def __init__(
        self,
        settings: SettingsRepository,
        schema: SettingsSchema,
        static: Mapping[str, object] | None = None,
        events: EventDispatcherInterface | None = None,
        check: SettingsCheck | None = None,
        secrets: SecretBox | None = None,
    ) -> None:
        """``static`` is the static configuration the stored settings are layered over.

        ``check`` is called with the settings that would be in force and the
        keys changed, before anything is written; it raises ValueError to
        refuse them.
        """
        self._settings = settings
        self._schema = schema
        self._static: Mapping[str, object] = static or {}
        self._events = events
        self._check = check
        self._secrets = secrets

    def __call__(self, values: Mapping[str, object], forget: Sequence[str] = ()) -> Settings:
        """Store ``values`` (by dotted key) and forget ``forget``; the settings now in force.

        Raises ValueError when a key is not editable, a value does not fit,
        or the result is inconsistent (an InvalidSetting naming the setting
        at fault when there is one), or ``check`` refuses the change.
        """
        normalized: dict[str, object] = {}

        for name, value in values.items():
            key = str(name)
            setting = self._schema.setting(key)
            typed = setting.normalize(value)

            if setting.type is SettingType.SECRET and isinstance(typed, str):
                typed = self._seal(key, typed)

            normalized[key] = typed

        for key in forget:
            self._schema.setting(key)

            if key in normalized:
                msg = f'Setting "{key}" cannot be both stored and forgotten.'
                raise InvalidSetting(msg, key)

        current = {**self._settings.all(), **normalized}
        after = {key: value for key, value in current.items() if key not in forget}
        resolved = Settings.resolve(self._static, after, self._schema)

        if not normalized and not forget:
            return resolved

        if self._check is not None:
            self._check(resolved, list(dict.fromkeys([*normalized, *forget])))

        if normalized:
            self._settings.put(normalized)

        if forget:
            self._settings.forget(*forget)

        if self._events is not None:
            self._events.dispatch(SettingsUpdated(tuple(normalized), tuple(forget)))

        return resolved

    def _seal(self, key: str, secret: str) -> str:
        """Raise InvalidSetting when there is no SecretBox to seal it with."""
        if self._secrets is None:
            msg = (
                f'Setting "{key}" is a secret and is stored only encrypted, '
                "which needs a SecretBox."
            )
            raise InvalidSetting(msg, key)

        return self._secrets.seal(secret)
