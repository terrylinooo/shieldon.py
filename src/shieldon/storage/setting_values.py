"""Validation and encoding shared by the SettingsRepository implementations."""

import json
import math
import re
from collections.abc import Mapping
from typing import Final, final

from shieldon import _php

_KEY: Final = re.compile(r"[A-Za-z][A-Za-z0-9_.-]{0,190}")
_MAX_DEPTH: Final = 32
_SCALARS: Final = (bool, int, float, str)


@final
class SettingValues:
    """Validation and encoding shared by the ``SettingsRepository`` implementations.

    Values are stored as JSON. Zero fractions are kept, so 1.0 reads back as
    a float, lists read back as lists and dicts as dicts. A value is None, a
    bool, an int, a finite float, a str (valid UTF-8), or a list or a dict
    with str keys of those, nested at most 32 deep: exactly the types that
    read back as they were written.

    Public API for store implementations (Shieldon's own and third-party
    ones), covered by semantic versioning.
    """

    @staticmethod
    def check_key(key: object) -> str:
        """PHP's ``assertKey()``: ``key``, or ValueError when it is not a valid key."""
        if not isinstance(key, str) or _KEY.fullmatch(key) is None:
            given = f'"{key}"' if isinstance(key, str) else _php.debug_type(key)
            msg = (
                "A setting key must be a letter followed by up to 190 of [A-Za-z0-9_.-], "
                f"{given} given."
            )
            raise ValueError(msg)

        return key

    @staticmethod
    def encode_all(values: Mapping[str, object]) -> dict[str, str]:
        """Validate every key and value of a ``put()`` call; the JSON of each value, by key.

        Raises ValueError when a key or a value is not valid.
        """
        return {SettingValues.check_key(key): _encode(key, value) for key, value in values.items()}

    @staticmethod
    def decode(text: str) -> object:
        """The value stored as ``text``, or None when it is not JSON Shieldon could have written."""
        try:
            value: object = json.loads(text, parse_constant=_refuse_constant)
        except (ValueError, RecursionError):
            return None

        return None if _php.nests_to(value, _MAX_DEPTH + 1) else value


def _encode(key: str, value: object) -> str:
    _check_value(key, value, 0)
    encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)

    try:
        encoded.encode("utf-8")
    except UnicodeEncodeError:
        msg = (
            f'Setting "{key}" cannot be stored: '
            "Malformed UTF-8 characters, possibly incorrectly encoded."
        )
        raise ValueError(msg) from None

    return encoded


def _check_value(key: str, value: object, depth: int) -> None:
    if depth > _MAX_DEPTH:
        msg = f'Setting "{key}" is nested too deeply.'
        raise ValueError(msg)

    if isinstance(value, float) and not math.isfinite(value):
        msg = f'Setting "{key}" must be a finite number.'
        raise ValueError(msg)

    if type(value) is list:
        for item in value:
            _check_value(key, item, depth + 1)
        return

    if type(value) is dict:
        for name, item in value.items():
            if not isinstance(name, str):
                msg = (
                    f'Setting "{key}" must have str keys in its dicts, {type(name).__name__} given.'
                )
                raise ValueError(msg)
            _check_value(key, item, depth + 1)
        return

    if value is not None and type(value) not in _SCALARS:
        msg = (
            f'Setting "{key}" must be None, a bool, int, float or str, or a list or dict '
            f"of those, {type(value).__name__} given."
        )
        raise ValueError(msg)


def _refuse_constant(name: str) -> object:
    """JSON has no NaN or Infinity, which Python's json module would read."""
    raise ValueError(name)
