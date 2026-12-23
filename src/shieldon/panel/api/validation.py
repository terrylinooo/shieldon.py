"""The input of the panel's API, checked as Laravel's validator checks it."""

import json
from collections.abc import Callable, Mapping
from typing import Final, final

from shieldon.panel.request import PanelRequest

# A field's rules, Laravel's way: "required", "string", "max:64",
# "confirmed", "required_without:code", "present", "array", "in:GET,POST",
# "starts_with:/".
type Rules = Mapping[str, tuple[str, ...]]

_MESSAGES: Final = {
    "required": "The {field} field is required.",
    "required_without": "The {field} field is required when {other} is not present.",
    "string": "The {field} field must be a string.",
    "max": "The {field} field must not be greater than {value} characters.",
    "confirmed": "The {field} field confirmation does not match.",
    "present": "The {field} field must be present.",
    "array": "The {field} field must be an array.",
    "items": "The {field} field must not have more than {value} items.",
    "in": "The selected {field} is invalid.",
    "starts_with": "The {field} field must start with one of the following: {value}.",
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


def items(value: object) -> list[object]:
    """An ``array`` input's values, in order: a JSON object's, a list's; none for anything else."""
    if isinstance(value, dict):
        return list(value.values())

    return list(value) if isinstance(value, list) else []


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

        if kind not in _IMPLICIT and not _present(value):
            continue

        if kind == "max" and isinstance(value, list | dict):
            kind = "items"

        test = _RULES.get(kind)

        if test is None:
            msg = f'"{rule}" is not a rule.'
            raise ValueError(msg)

        if test(name, value, data, argument):
            return _MESSAGES[kind].format(
                field=field, other=argument.replace("_", " "), value=argument.replace(",", ", ")
            )

    return None


# The rules checked on a field that is missing or empty too.
_IMPLICIT: Final = frozenset({"required", "present", "required_without"})

# Whether a value breaks a rule, given the field's name, its value, the
# whole input and the rule's argument.
type _Test = Callable[[str, object, Mapping[str, object], str], bool]

_RULES: Final[Mapping[str, _Test]] = {
    "required": lambda name, value, data, argument: not _present(value),
    "present": lambda name, value, data, argument: name not in data,
    "required_without": lambda name, value, data, argument: (
        not _present(value) and not _present(data.get(argument))
    ),
    "string": lambda name, value, data, argument: not isinstance(value, str),
    "items": lambda name, value, data, argument: (
        isinstance(value, list | dict) and len(value) > int(argument)
    ),
    "max": lambda name, value, data, argument: (
        isinstance(value, str) and len(value) > int(argument)
    ),
    "array": lambda name, value, data, argument: not isinstance(value, list | dict),
    "in": lambda name, value, data, argument: value not in argument.split(","),
    "starts_with": lambda name, value, data, argument: (
        not isinstance(value, str) or not value.startswith(tuple(argument.split(",")))
    ),
    "confirmed": lambda name, value, data, argument: data.get(f"{name}_confirmation") != value,
}


def _present(value: object) -> bool:
    return (
        value is not None and not (isinstance(value, str) and value.strip() == "") and value != []
    )
