"""One editable setting: its key, its type and its bounds."""

import re
from dataclasses import dataclass, field
from typing import Final, final

from shieldon import _php
from shieldon.enums.setting_type import SettingType
from shieldon.net.ip_range import IpRange
from shieldon.settings.invalid_setting import InvalidSetting
from shieldon.storage.setting_values import SettingValues

_MAX_STRING: Final = 2048
_MAX_ITEMS: Final = 10_000
# A service account's JSON key is a few kilobytes.
_MAX_SECRET: Final = 65_536
# PHP's '/^-?\d{1,18}\z/': ASCII digits only.
_INTEGER: Final = re.compile(r"-?[0-9]{1,18}")
# filter_var(FILTER_VALIDATE_BOOL, FILTER_NULL_ON_FAILURE), after PHP's trim().
_TRUE: Final = frozenset({"1", "true", "on", "yes"})
_FALSE: Final = frozenset({"0", "false", "off", "no", ""})


@final
@dataclass(frozen=True, slots=True)
class Setting:
    """One editable setting: its key, its type and its bounds.

    ``normalize()`` turns a value from any source (a configuration file, an
    environment string, a form) into the typed value, or refuses it, so a
    wrong value fails where it is entered instead of weakening the firewall.

    - ``min`` / ``max``: the smallest and largest integer allowed.
    - ``pattern``: a regular expression every string must match, searched
      as PHP's ``preg_match()`` does (anchor it to match the whole string).
    - ``choices``: the only strings allowed, when not empty; an admin panel
      offers them as options.

    Raises ValueError when the key is not a valid setting key, TypeError
    when ``choices`` is a single string.
    """

    key: str
    type: SettingType
    min: int | None = None
    max: int | None = None
    pattern: re.Pattern[str] | None = None
    choices: tuple[str, ...] = field(default=())

    def __post_init__(self) -> None:
        SettingValues.check_key(self.key)

        choices: object = self.choices  # the annotation cannot stop a str at run time

        if isinstance(choices, str):
            # tuple("abc") would silently allow "a", "b" and "c".
            msg = f'Setting "{self.key}": choices must be a sequence of strings, not a string.'
            raise TypeError(msg)

        object.__setattr__(self, "choices", tuple(self.choices))

    def normalize(self, value: object, name: str | None = None) -> object:
        """The typed value.

        ``name`` is how error messages name the setting, such as
        "shieldon.filters.cookie.limit"; by default 'Setting "<key>"'.
        Raises InvalidSetting when the value does not fit the setting.
        """
        return _Normalizer(self, f'Setting "{self.key}"' if name is None else name).typed(value)


class _Normalizer:
    __slots__ = ("_name", "_setting")

    def __init__(self, setting: Setting, name: str) -> None:
        self._setting = setting
        self._name = name

    def typed(self, value: object) -> object:  # noqa: PLR0911 -- one branch per type, as PHP's match
        match self._setting.type:
            case SettingType.BOOL:
                return self._bool(value)
            case SettingType.INT:
                return self._int(value)
            case SettingType.NULLABLE_INT:
                return None if value is None else self._int(value)
            case SettingType.STRING:
                return self._string(value)
            case SettingType.NULLABLE_STRING:
                return None if value is None or value == "" else self._string(value)
            case SettingType.STRINGS:
                return self._strings(value)
            case SettingType.IP_RANGES:
                return self._ip_ranges(value)
            case SettingType.NAMES:
                return self._names(value)
            case SettingType.SECRET:
                return self._secret(value)

    def _bool(self, value: object) -> bool:
        if isinstance(value, str):
            word = _php.lower(_php.trim(value))
            if word in _TRUE:
                return True
            if word in _FALSE:
                return False

        if type(value) is bool:
            return value

        raise self._invalid("true or false")

    def _int(self, value: object) -> int:
        if isinstance(value, str) and _INTEGER.fullmatch(value) is not None:
            value = int(value)

        if type(value) is not int:
            nullable = self._setting.type is SettingType.NULLABLE_INT
            raise self._invalid("an integer or null" if nullable else "an integer")

        low, high = self._setting.min, self._setting.max
        if (low is not None and value < low) or (high is not None and value > high):
            msg = f"{self._name} must be {self._range()}, {value} given."
            raise InvalidSetting(msg, self._setting.key)

        return value

    def _string(self, value: object) -> str:
        if not isinstance(value, str) or len(_php.utf8_bytes(value)) > _MAX_STRING:
            raise self._invalid(f"a string of at most {_MAX_STRING} bytes")

        pattern, choices = self._setting.pattern, self._setting.choices
        if (pattern is not None and pattern.search(value) is None) or (
            choices and value not in choices
        ):
            msg = f'{self._name} does not accept "{value}".'
            raise InvalidSetting(msg, self._setting.key)

        return value

    def _strings(self, value: object) -> list[str]:
        if not isinstance(value, list | tuple) or len(value) > _MAX_ITEMS:
            raise self._invalid("a list of strings")

        return [self._string(item) for item in value]

    def _ip_ranges(self, value: object) -> list[str]:
        ranges = self._strings(value)

        for notation in ranges:
            try:
                IpRange.parse(notation)
            except ValueError as e:
                msg = f"{self._name}: {e}"
                raise InvalidSetting(msg, self._setting.key) from e

        return ranges

    def _names(self, value: object) -> list[str]:
        expected = "a list of names, or names separated by commas"
        items: object = value
        if value is None:
            items = []
        elif isinstance(value, str):
            items = value.split(",")

        if not isinstance(items, list | tuple) or len(items) > _MAX_ITEMS:
            raise self._invalid(expected)

        names: list[str] = []
        for item in items:
            if not isinstance(item, str) or len(_php.utf8_bytes(item)) > _MAX_STRING:
                raise self._invalid(expected)

            name = _php.lower(_php.trim(item))
            if name != "" and name not in names:
                names.append(name)

        unknown = [name for name in names if name not in self._setting.choices]
        if self._setting.choices and unknown:
            listed = '", "'.join(unknown)
            msg = f'{self._name} does not accept "{listed}".'
            raise InvalidSetting(msg, self._setting.key)

        return names

    def _secret(self, value: object) -> str | None:
        """The message never quotes the value: it is a credential."""
        if value is None or value == "":
            return None

        if not isinstance(value, str) or len(_php.utf8_bytes(value)) > _MAX_SECRET:
            raise self._invalid(f"a string of at most {_MAX_SECRET} bytes, or null")

        return value

    def _range(self) -> str:
        low, high = self._setting.min, self._setting.max
        if low is not None and high is not None:
            return f"between {low} and {high}"
        if low is not None:
            return f"at least {low}"
        return f"at most {high}"

    def _invalid(self, expected: str) -> InvalidSetting:
        return InvalidSetting(f"{self._name} must be {expected}.", self._setting.key)
