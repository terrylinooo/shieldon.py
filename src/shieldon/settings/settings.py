"""The settings in force: the static configuration with the stored settings layered over it."""

from collections.abc import Mapping
from typing import Final, Self, final

from shieldon.alerts.secret import Secret
from shieldon.contracts.secret_box import SecretBox
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.settings.unreadable_secret import UnreadableSecret

_MISSING: Final = object()
# Held by resolve() only: PHP's constructor is private.
_RESOLVED: Final = object()


@final
class Settings:
    """The settings in force: the static configuration with the stored settings layered over it.

    Every key of the schema holds a value of its type, whether it came from
    the static configuration (where an environment string such as "60" is
    read as 60) or from the store (``SettingsRepository``). Keys outside the
    schema are taken from the static configuration as they are. Stored keys
    the schema does not know, left by an older version or another app, are
    ignored.

    A stored value that fails its setting is refused with an exception
    rather than skipped: UpdateSettings never stores one, so it means the
    store was edited by hand, and falling back silently could weaken the
    firewall without anyone noticing.

    Read-only: what it gives out is a copy (dicts and lists), so a caller
    cannot change the settings in force.
    """

    __slots__ = ("_prefix", "_stored", "_values")

    def __init__(
        self, values: dict[str, object], stored: frozenset[str], prefix: str, *, _token: object
    ) -> None:
        """Use ``resolve()``: TypeError otherwise, as nothing here is checked."""
        if _token is not _RESOLVED:
            msg = "Build Settings with Settings.resolve()."
            raise TypeError(msg)

        self._values = values
        self._stored = stored
        self._prefix = prefix

    @classmethod
    def resolve(
        cls,
        static: Mapping[str, object],
        stored: Mapping[str, object],
        schema: SettingsSchema,
        prefix: str = "",
    ) -> Self:
        """The settings in force.

        - ``static``: the static configuration, nested
          (``{"rules": {"ip": {...}}}``).
        - ``stored``: stored settings by dotted key (``SettingsRepository.all()``).
        - ``prefix``: put before keys in error messages, such as "shieldon."
          for a configuration file of that name.

        Raises ValueError (InvalidSetting) when a value does not fit its setting.
        """
        values = _copied_dict(static)
        applied: set[str] = set()

        for key, setting in schema.all().items():
            name = None if prefix == "" else prefix + key

            if key in stored:
                where = None if name is None else f"{name} (stored)"
                values = _put(values, key, setting.normalize(stored[key], where))
                applied.add(key)
            elif (found := _find(static, key)) is not _MISSING:
                values = _put(values, key, setting.normalize(found, name))

        settings = cls(values, frozenset(applied), prefix, _token=_RESOLVED)
        schema.assert_consistent(settings.get)

        return settings

    def get(self, key: str, default: object = None) -> object:
        """A setting by dotted key, or ``default`` when it is not set."""
        found = _find(self._values, key)

        return default if found is _MISSING else _copy(found)

    def section(self, key: str) -> dict[str, object]:
        """The settings under a dotted key, for example "filters.frequency".

        Raises ValueError when the key holds something other than a dict.
        """
        value = self.get(key, {})

        if not isinstance(value, dict):
            raise self._invalid(key, "an array")

        return value

    def all(self) -> dict[str, object]:
        """Every setting, nested."""
        return _copied_dict(self._values)

    def is_stored(self, key: str) -> bool:
        """Whether the value of a key comes from the store rather than the static configuration."""
        return key in self._stored

    def secret(self, key: str, box: SecretBox | None) -> Secret | None:
        """A credential (``SettingType.SECRET``).

        The static value as it is, or the stored one opened by ``box``,
        since UpdateSettings stores it sealed. None when it is not set.
        Raises UnreadableSecret when the stored value cannot be opened or
        there is no ``box`` to open it, ValueError when the key holds
        something other than a string.
        """
        value = self.get(key)

        if value is None:
            return None

        if not isinstance(value, str):
            raise self._invalid(key, "a string or null")

        if not self.is_stored(key):
            return Secret(value)

        if box is None:
            raise UnreadableSecret.no_box(key)

        try:
            return Secret(box.open(value))
        except UnreadableSecret as e:
            raise e.for_key(key) from None

    def boolean(self, key: str, default: bool) -> bool:
        value = self.get(key, default)

        if type(value) is not bool:
            raise self._invalid(key, "true or false")

        return value

    def integer(self, key: str, default: int) -> int:
        value = self.get(key, default)

        if type(value) is not int:
            raise self._invalid(key, "an integer")

        return value

    def nullable_integer(self, key: str, default: int | None = None) -> int | None:
        value = self.get(key, default)

        if value is not None and type(value) is not int:
            raise self._invalid(key, "an integer or null")

        return value

    def strings(self, key: str) -> list[str]:
        value = self.get(key, [])

        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise self._invalid(key, "a list of strings")

        return value

    def _invalid(self, key: str, expected: str) -> ValueError:
        name = f'Setting "{key}"' if self._prefix == "" else self._prefix + key

        return ValueError(f"{name} must be {expected}.")


def _find(values: object, key: str) -> object:
    for segment in key.split("."):
        if not isinstance(values, Mapping) or segment not in values:
            return _MISSING

        values = values[segment]

    return values


def _put(values: Mapping[str, object], key: str, value: object) -> dict[str, object]:
    first, _, rest = key.partition(".")
    result = dict(values)

    if rest == "":
        result[first] = value
        return result

    inner = values.get(first)
    result[first] = _put(inner if isinstance(inner, Mapping) else {}, rest, value)

    return result


def _copied_dict(values: Mapping[str, object]) -> dict[str, object]:
    return {key: _copy(value) for key, value in values.items()}


def _copy(value: object) -> object:
    """A copy of the dicts and lists in ``value``; anything else is shared as it is."""
    if isinstance(value, Mapping):
        return {key: _copy(item) for key, item in value.items()}

    if isinstance(value, list):
        return [_copy(item) for item in value]

    return value
