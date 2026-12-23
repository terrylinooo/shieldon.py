"""The input of the panel's API, checked as Laravel's validator checks it."""

import json
from collections.abc import Mapping
from typing import Final, final

from shieldon.panel.request import PanelRequest

# A field's rules, Laravel's way: "required", "string", "max:64",
# "confirmed", "required_without:code".
type Rules = Mapping[str, tuple[str, ...]]

_MESSAGES: Final = {
    "required": "The {field} field is required.",
    "required_without": "The {field} field is required when {other} is not present.",
    "string": "The {field} field must be a string.",
    "max": "The {field} field must not be greater than {value} characters.",
    "confirmed": "The {field} field confirmation does not match.",
}


@final
class Invalid(Exception):
    """The input is refused: the messages by input. The panel answers it with 422."""

    def __init__(self, errors: dict[str, list[str]]) -> None:
        super().__init__(next(iter(errors.values()))[0])
        self.errors = errors

    @classmethod
    def one(cls, field: str, message: str) -> "Invalid":
        return cls({field: [message]})


def body(request: PanelRequest) -> dict[str, object]:
    """The JSON object a request carries; empty for anything else (``$request->all()``)."""
    content_type = (request.header("content-type") or "").split(";", 1)[0].strip().lower()

    if not (content_type.endswith("/json") or content_type.endswith("+json")):
        return {}

    try:
        data = json.loads(request.body)
    except (ValueError, RecursionError):
        # Not JSON, not UTF-8, or nested past what the parser recurses into.
        return {}

    return data if isinstance(data, dict) and _decodable(data) else {}


# PHP's json_decode() default depth: a document nested deeper is refused.
_MAX_DEPTH: Final = 512


def _decodable(data: object) -> bool:
    """Whether PHP's json_decode() would take the document ``data`` was parsed from.

    It refuses one nested deeper than ``_MAX_DEPTH`` (JSON_ERROR_DEPTH) and
    one with a string, key or value, that is not Unicode: a lone surrogate
    escape such as ``"\\ud800"`` (JSON_ERROR_UTF16), which Python parses
    into a string that cannot be encoded. Laravel then sees empty input.
    """
    pending: list[tuple[object, int]] = [(data, 1)]

    while pending:
        value, depth = pending.pop()

        if isinstance(value, dict | list) and depth > _MAX_DEPTH:
            return False

        if isinstance(value, str):
            items: list[object] = [value]
        elif isinstance(value, dict):
            items = [*value.keys()]
            pending.extend((item, depth + 1) for item in value.values())
        elif isinstance(value, list):
            items = []
            pending.extend((item, depth + 1) for item in value)
        else:
            continue

        for text in items:
            try:
                str(text).encode("utf-8")
            except UnicodeEncodeError:
                return False

    return True


def validate(data: Mapping[str, object], rules: Rules) -> dict[str, object]:
    """The fields of ``rules`` that ``data`` holds; Invalid when one breaks its rules.

    A field missing (or null, or empty) is checked only against
    ``required`` and ``required_without``, as Laravel skips the other rules
    of an empty field. Each field gets its first broken rule's message.
    """
    errors: dict[str, list[str]] = {}

    for name, listed in rules.items():
        value = data.get(name)
        message = _check(name, value, data, listed)

        if message is not None:
            errors[name] = [message]

    if errors:
        raise Invalid(errors)

    return {name: data[name] for name in rules if _present(data.get(name))}


def _check(
    name: str, value: object, data: Mapping[str, object], listed: tuple[str, ...]
) -> str | None:
    field = name.replace("_", " ")

    for rule in listed:
        kind, _, argument = rule.partition(":")
        broken = False

        if kind == "required":
            broken = not _present(value)
        elif kind == "required_without":
            broken = not _present(value) and not _present(data.get(argument))
        elif not _present(value):
            continue
        elif kind == "string":
            broken = not isinstance(value, str)
        elif kind == "max":
            broken = isinstance(value, str) and len(value) > int(argument)
        elif kind == "confirmed":
            broken = data.get(f"{name}_confirmation") != value
        else:
            msg = f'"{rule}" is not a rule.'
            raise ValueError(msg)

        if broken:
            return _MESSAGES[kind].format(
                field=field, other=argument.replace("_", " "), value=argument
            )

    return None


def _present(value: object) -> bool:
    return (
        value is not None and not (isinstance(value, str) and value.strip() == "") and value != []
    )
