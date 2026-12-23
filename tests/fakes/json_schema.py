"""The JSON Schema subset of the panel contract, checked as its README says.

(PHP: tests/Laravel/Fixtures/JsonSchemaSubset.php.) ``$ref``, ``anyOf``,
``type``, ``enum``, ``format`` (``date-time``: UTC, seconds, ``+00:00``),
``properties``, ``required``, ``additionalProperties``, ``items``,
``minimum``, ``maximum``, ``minItems``, ``maxItems``, ``maxLength`` and
``pattern`` (unanchored); anything else in a schema is refused, so a new
keyword in the contract is not silently ignored.
"""

import re
from typing import Any, Final

_KNOWN: Final = frozenset(
    {
        "$ref",
        "anyOf",
        "type",
        "enum",
        "format",
        "properties",
        "required",
        "additionalProperties",
        "items",
        "minimum",
        "maximum",
        "minItems",
        "maxItems",
        "maxLength",
        "pattern",
        "description",
        "default",
        "examples",
        "example",
    }
)
_DATE_TIME: Final = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+00:00")


def errors(
    document: dict[str, Any], schema: dict[str, Any], value: object, at: str = ""
) -> list[str]:
    """What is wrong with ``value`` against ``schema``, a schema of ``document``; [] for nothing."""
    unknown = {key for key in schema if not key.startswith("x-")} - _KNOWN

    if unknown:
        return [f"{at or '/'}: the schema has keywords outside the subset: {sorted(unknown)}"]

    if "$ref" in schema:
        return errors(document, resolve(document, schema["$ref"]), value, at)

    found: list[str] = []

    if "anyOf" in schema and all(errors(document, one, value, at) for one in schema["anyOf"]):
        found.append(f"{at or '/'}: matches none of anyOf")

    if "type" in schema:
        kinds = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]

        if not any(_is(value, kind) for kind in kinds):
            return [f"{at or '/'}: {value!r} is not {kinds}"]

    if "enum" in schema and not any(_same(value, one) for one in schema["enum"]):
        found.append(f"{at or '/'}: {value!r} is not one of {schema['enum']}")

    if isinstance(value, str):
        found.extend(_string(schema, value, at))

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            found.append(f"{at or '/'}: {value} < {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            found.append(f"{at or '/'}: {value} > {schema['maximum']}")

    if isinstance(value, list):
        found.extend(_list(document, schema, value, at))

    if isinstance(value, dict):
        found.extend(_object(document, schema, value, at))

    return found


def resolve(document: dict[str, Any], ref: str) -> dict[str, Any]:
    node: Any = document

    for part in ref.removeprefix("#/").split("/"):
        node = node[part]

    return dict(node)


def _string(schema: dict[str, Any], value: str, at: str) -> list[str]:
    found = []

    if "maxLength" in schema and len(value) > schema["maxLength"]:
        found.append(f"{at or '/'}: longer than {schema['maxLength']}")
    if "pattern" in schema and re.search(schema["pattern"], value) is None:
        found.append(f"{at or '/'}: {value!r} does not match {schema['pattern']}")
    if schema.get("format") == "date-time" and _DATE_TIME.fullmatch(value) is None:
        found.append(f"{at or '/'}: {value!r} is not a contract date-time")

    return found


def _list(document: dict[str, Any], schema: dict[str, Any], value: list[Any], at: str) -> list[str]:
    found = []

    if "minItems" in schema and len(value) < schema["minItems"]:
        found.append(f"{at or '/'}: fewer than {schema['minItems']} items")
    if "maxItems" in schema and len(value) > schema["maxItems"]:
        found.append(f"{at or '/'}: more than {schema['maxItems']} items")
    if "items" in schema:
        for index, item in enumerate(value):
            found.extend(errors(document, schema["items"], item, f"{at}/{index}"))

    return found


def _object(
    document: dict[str, Any], schema: dict[str, Any], value: dict[str, Any], at: str
) -> list[str]:
    found = [f"{at}/{name}: missing" for name in schema.get("required", []) if name not in value]
    properties = schema.get("properties", {})
    extra = schema.get("additionalProperties", True)

    for name, item in value.items():
        if name in properties:
            found.extend(errors(document, properties[name], item, f"{at}/{name}"))
        elif extra is False:
            found.append(f"{at}/{name}: not allowed")
        elif isinstance(extra, dict):
            found.extend(errors(document, extra, item, f"{at}/{name}"))

    return found


_KINDS: Final[dict[str, Any]] = {
    "string": lambda value: isinstance(value, str),
    "integer": lambda value: isinstance(value, int) and not isinstance(value, bool),
    "number": lambda value: isinstance(value, (int, float)) and not isinstance(value, bool),
    "boolean": lambda value: isinstance(value, bool),
    "object": lambda value: isinstance(value, dict),
    "array": lambda value: isinstance(value, list),
    "null": lambda value: value is None,
}


def _is(value: object, kind: str) -> bool:
    return bool(_KINDS[kind](value))


def _same(value: object, one: object) -> bool:
    return type(value) is type(one) and value == one
