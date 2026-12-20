"""Reading and writing the JSON the edge providers speak (internal)."""

import json
from typing import Final, final

from shieldon import _php

# A decoded JSON object or array, as json_decode($json, true) gives it.
type Json = dict[str, object] | list[object]

# json_decode()'s default depth.
_DEPTH: Final = 512


@final
class EdgeJson:
    """Reading and writing the JSON the edge providers speak.

    Internal to Shieldon: not covered by semantic versioning.
    """

    @staticmethod
    def decode(text: str) -> Json | None:
        """``json_decode($text, true)`` when it gives an object or array, None otherwise.

        As PHP: text that is not UTF-8, NaN and Infinity, or JSON nested 512
        deep or more is refused.
        """
        try:
            _php.utf8_bytes(text).decode("utf-8")
            value: object = json.loads(text, parse_constant=_refuse_constant)
        except (ValueError, RecursionError):
            return None

        if not isinstance(value, dict | list) or _php.nests_to(value, _DEPTH):
            return None

        return value

    @staticmethod
    def get(json_value: object, key: str) -> object:
        """``$json[$key] ?? null``: the value at ``key`` of a JSON object, or None."""
        return json_value.get(key) if isinstance(json_value, dict) else None

    @staticmethod
    def dig(json_value: object, *keys: str) -> object:
        """The value at ``keys`` in a decoded answer, or None."""
        value = json_value

        for key in keys:
            if not isinstance(value, dict) or key not in value:
                return None

            value = value[key]

        return value

    @staticmethod
    def encode(value: object) -> str:
        """``value`` as JSON, slashes unescaped (``JSON_UNESCAPED_SLASHES``), compact."""
        return json.dumps(value, separators=(",", ":"), allow_nan=False)

    @staticmethod
    def strings(value: object) -> list[str] | None:
        """The strings of a JSON list, or None when ``value`` is not a list of strings.

        As PHP's ``array_is_list()``: an object keyed "0", "1", ... in order
        (an empty one too) counts as a list.
        """
        items = EdgeJson.items(value)

        if items is None or not all(isinstance(item, str) for item in items):
            return None

        return [item for item in items if isinstance(item, str)]

    @staticmethod
    def values(value: object) -> list[object]:
        """What ``foreach`` walks in a PHP array: a list's items, an object's values, or none."""
        if isinstance(value, dict):
            return list(value.values())

        return value if isinstance(value, list) else []

    @staticmethod
    def items(value: object) -> list[object] | None:
        """``value`` as a PHP list: a JSON list, or an object keyed "0", "1", ... in order."""
        if isinstance(value, list):
            return value

        if isinstance(value, dict) and list(value) == [str(i) for i in range(len(value))]:
            return list(value.values())

        return None


def _refuse_constant(name: str) -> object:
    """PHP's json_decode() refuses NaN and Infinity."""
    msg = f"{name} is not JSON"
    raise ValueError(msg)
