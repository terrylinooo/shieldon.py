"""The query of the panel's lists, checked as Laravel's validator checks it."""

import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final, final

from shieldon.panel.api.validation import Invalid

# A date, or a date and time with an optional offset: "since" and "until"
# are ISO 8601, not the relative words ("tomorrow") a date parser may take.
ISO_8601: Final = re.compile(
    r"\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}(:\d{2}(\.\d{1,6})?)?(Z|[+-]\d{2}:?\d{2})?)?"
)
# PHP's FILTER_VALIDATE_INT: an optional sign, no leading zero, white space around.
_INTEGER: Final = re.compile(r"\s*[+-]?(0|[1-9][0-9]*)\s*")
_MAX_INT: Final = 2**63 - 1
# The most a page number may be, as the PHP panel's lists take it.
MAX_PAGE: Final = 1_000_000


@final
@dataclass(frozen=True, slots=True)
class Field:
    """One query parameter's rules: Laravel's ``nullable`` and one kind.

    - ``kind`` ``string`` (``max`` characters at most when given),
      ``integer`` (between ``min`` and ``max``), ``choice`` (one of
      ``choices``) or ``date`` (``ISO_8601``, and a real date).
    """

    kind: str
    min: int | None = None
    max: int | None = None
    choices: Collection[str] = ()


def checked(query: Mapping[str, str], fields: Mapping[str, Field]) -> dict[str, object]:
    """The fields ``query`` holds, parsed; Invalid naming each field that breaks its rule.

    An empty value is no value (Laravel's ``ConvertEmptyStringsToNull``).
    Integers come back as ``int``, dates as aware ``datetime`` (a date or
    a time without an offset is in UTC), anything else as given.
    """
    values: dict[str, object] = {}
    errors: dict[str, list[str]] = {}

    for name, field in fields.items():
        raw = query.get(name)

        if raw is None or raw == "":
            continue

        try:
            values[name] = _parse(name.replace("_", " "), raw, field)
        except ValueError as error:
            errors[name] = [str(error)]

    if errors:
        raise Invalid(errors)

    return values


def paging(values: Mapping[str, object], default: int = 25) -> tuple[int, int]:
    """The page and the page's size the checked query asks for."""
    page = values.get("page", 1)
    per_page = values.get("per_page", default)

    return (page if isinstance(page, int) else 1), (
        per_page if isinstance(per_page, int) else default
    )


def _parse(field: str, raw: str, rule: Field) -> object:
    if rule.kind == "string":
        if rule.max is not None and len(raw) > rule.max:
            msg = f"The {field} field must not be greater than {rule.max} characters."
            raise ValueError(msg)

        return raw

    if rule.kind == "integer":
        return _integer(field, raw, rule)

    if rule.kind == "choice":
        if raw not in rule.choices:
            msg = f"The selected {field} is invalid."
            raise ValueError(msg)

        return raw

    return _date(field, raw)


def _integer(field: str, raw: str, rule: Field) -> int:
    number = int(raw) if _INTEGER.fullmatch(raw) else None

    if number is None or abs(number) > _MAX_INT:
        msg = f"The {field} field must be an integer."
        raise ValueError(msg)

    if rule.min is not None and number < rule.min:
        msg = f"The {field} field must be at least {rule.min}."
        raise ValueError(msg)

    if rule.max is not None and number > rule.max:
        msg = f"The {field} field must not be greater than {rule.max}."
        raise ValueError(msg)

    return number


def _date(field: str, raw: str) -> datetime:
    if ISO_8601.fullmatch(raw) is None:
        msg = f"The {field} field format is invalid."
        raise ValueError(msg)

    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        msg = f"The {field} field must be a valid date."
        raise ValueError(msg) from None

    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)
