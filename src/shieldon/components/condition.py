"""One condition of a component built in the panel."""

import dataclasses
import re
from collections.abc import Mapping
from typing import ClassVar, Final, Self, TypedDict, final

from shieldon import _php
from shieldon.components.glob import Glob
from shieldon.components.invalid_component import InvalidComponent
from shieldon.enums.condition_field import ConditionField
from shieldon.enums.condition_operator import ConditionOperator
from shieldon.http.request_path import RequestPath
from shieldon.inspection.visitor import Visitor
from shieldon.net.ip_range import IpRange

_HEADER_NAME: Final = re.compile(r"[A-Za-z0-9-]{1,64}")
_CONTROL: Final = re.compile(r"[\x00-\x1f\x7f]")


class ConditionData(TypedDict):
    """A condition as it is stored (``Condition.to_dict()``)."""

    field: str
    operator: str
    value: str
    header: str | None
    negate: bool


@final
@dataclasses.dataclass(frozen=True, slots=True, init=False)
class Condition:
    """One condition of a component built in the panel.

    A part of the request (ConditionField), how it is compared
    (ConditionOperator) and with what, and whether the outcome is turned
    around (``negate``).

    The path compared is one reading of the request's (Visitor's
    ``normalized_path`` or ``router_path``; ``Component.matches()`` says
    which), and a path value must be written resolved (decoded, without
    "//", ".", ".." or a trailing "/"), so "/admin" cannot be walked around
    as "/%61dmin" or "/admin/". "Starts with" stops at a segment:
    "/webhooks" matches "/webhooks" and "/webhooks/github", not
    "/webhooksevil". A GET condition also matches HEAD, which every
    framework answers as a GET.

    There is no regular expression anywhere: a path is matched exactly, by
    its start or by a pattern with "*" (Glob), and text by containing a
    fragment, so no value can make a match backtrack. Values are plain text
    of at most MAX_VALUE bytes, without control characters.

    - ``value``: what the request is compared with; empty for
      ``ConditionOperator.PRESENT``.
    - ``header``: the header's name, for ``ConditionField.HEADER`` only.
    """

    MAX_VALUE: ClassVar[int] = 512
    # The most "*" a path pattern may hold.
    MAX_STARS: ClassVar[int] = 8
    HEADER_NAME: ClassVar[re.Pattern[str]] = _HEADER_NAME
    METHODS: ClassVar[tuple[str, ...]] = (
        "GET",
        "HEAD",
        "POST",
        "PUT",
        "PATCH",
        "DELETE",
        "OPTIONS",
    )

    field: ConditionField
    operator: ConditionOperator
    value: str
    header: str | None
    negate: bool
    # Parsed from the value, not given: dataclasses.replace() builds anew.
    _range: IpRange | None = dataclasses.field(init=False, repr=False, compare=False)

    def __init__(
        self,
        field: ConditionField,
        operator: ConditionOperator,
        value: str = "",
        header: str | None = None,
        negate: bool = False,
    ) -> None:
        """Raise InvalidComponent when the condition does not fit, naming the field at fault.

        Raise TypeError when ``negate`` is not a bool, as PHP's strict types
        do: a truthy 1 would turn the condition around without a word.
        """
        switch: object = negate  # the annotation cannot stop a 1 at run time

        if not isinstance(switch, bool):
            msg = f'"negate" must be a bool, {_php.debug_type(switch)} given.'
            raise TypeError(msg)

        if operator not in field.operators():
            msg = f'A {field.value} condition cannot use "{operator.value}".'
            raise InvalidComponent(msg, "operator")

        if field is ConditionField.HEADER:
            if header is None or _HEADER_NAME.fullmatch(header) is None:
                msg = (
                    'A header condition needs a header name of letters, digits and "-" '
                    "(at most 64)."
                )
                raise InvalidComponent(msg, "header")
        elif header is not None:
            msg = f"Only a header condition takes a header name, not a {field.value} one."
            raise InvalidComponent(msg, "header")

        object.__setattr__(self, "field", field)
        object.__setattr__(self, "operator", operator)
        object.__setattr__(self, "value", value)
        object.__setattr__(self, "header", header)
        object.__setattr__(self, "negate", negate)
        object.__setattr__(self, "_range", self._check())

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> Self:
        """Read ``{field, operator, value?, header?, negate?}``.

        Raise InvalidComponent when it does not fit.
        """
        field = _php.try_from(ConditionField, data.get("field"))
        operator = _php.try_from(ConditionOperator, data.get("operator"))

        if field is None:
            msg = "Choose what the condition reads: path, method, header, user_agent or ip."
            raise InvalidComponent(msg, "field")

        if operator is None:
            msg = "Choose how the condition compares."
            raise InvalidComponent(msg, "operator")

        value = data.get("value")
        header = data.get("header")
        negate = data.get("negate")
        value = "" if value is None else value
        negate = False if negate is None else negate

        if not isinstance(value, str):
            msg = "The value must be text."
            raise InvalidComponent(msg, "value")

        if header is not None and not isinstance(header, str):
            msg = "The header name must be text."
            raise InvalidComponent(msg, "header")

        if not isinstance(negate, bool):
            msg = '"negate" must be true or false.'
            raise InvalidComponent(msg, "negate")

        return cls(field, operator, value, None if header == "" else header, negate)

    def to_dict(self) -> ConditionData:
        return {
            "field": self.field.value,
            "operator": self.operator.value,
            "value": self.value,
            "header": self.header,
            "negate": self.negate,
        }

    def matches(self, visitor: Visitor, path: str | None = None) -> bool:
        """Whether the condition holds, turned around when negated.

        ``path`` is the reading of the path to compare; the resolved one
        (``normalized_path``) when None.
        """
        return self._holds(visitor, visitor.normalized_path if path is None else path) is not (
            self.negate
        )

    def _holds(self, visitor: Visitor, path: str) -> bool:
        match self.field:
            case ConditionField.PATH:
                return self._path(path)
            case ConditionField.METHOD:
                return self._method(_php.upper(visitor.method))
            case ConditionField.HEADER:
                return self._text(visitor.header(self.header or ""))
            case ConditionField.USER_AGENT:
                return self._text(visitor.user_agent)
            case ConditionField.IP:
                return self._range is not None and self._range.contains(visitor.ip)

    def _path(self, path: str) -> bool:
        if self.operator is ConditionOperator.PREFIX:
            return self._starts_with(path)
        if self.operator is ConditionOperator.GLOB:
            return Glob.matches(self.value, path)
        return path == self.value

    def _starts_with(self, path: str) -> bool:
        """Whether ``path`` is the value's path or below it, segment by segment.

        An empty segment right after it is not below it: to the router,
        "/webhooks/" (an encoded "/") and "/webhooks//x" are other routes.
        """
        below = len(self.value) + 1

        return self.value in {"/", path} or (
            path.startswith(self.value + "/") and path[below : below + 1] not in {"", "/"}
        )

    def _method(self, method: str) -> bool:
        return method == self.value or (self.value == "GET" and method == "HEAD")

    def _text(self, subject: str | None) -> bool:
        if subject is None:
            return False

        if self.operator is ConditionOperator.PRESENT:
            return _php.trim(subject) != ""

        if self.operator is ConditionOperator.CONTAINS:
            return _php.lower(self.value) in _php.lower(subject)

        if self.field is ConditionField.USER_AGENT:
            return _php.lower(subject) == _php.lower(self.value)

        return subject == self.value

    def _check(self) -> IpRange | None:
        """Check the value for the field and operator, and parse a range once.

        Raise InvalidComponent when the value does not fit.
        """
        if self.operator is ConditionOperator.PRESENT:
            if self.value != "":
                msg = 'A "present" condition takes no value.'
                raise InvalidComponent(msg, "value")

            return None

        if (
            _php.trim(self.value) == ""
            or len(self.value.encode("utf-8", "surrogatepass")) > self.MAX_VALUE
            or _CONTROL.search(self.value) is not None
        ):
            msg = (
                f"The value must be text of 1 to {self.MAX_VALUE} bytes, "
                "without control characters."
            )
            raise InvalidComponent(msg, "value")

        if self.field is ConditionField.PATH:
            self._check_path()

        if self.field is ConditionField.METHOD and self.value not in self.METHODS:
            msg = f"The method must be one of {', '.join(self.METHODS)}, in capitals."
            raise InvalidComponent(msg, "value")

        if self.field is not ConditionField.IP:
            return None

        try:
            return IpRange.parse(self.value)
        except ValueError as e:
            raise InvalidComponent(str(e), "value") from e

    def _check_path(self) -> None:
        if not self.value.startswith("/"):
            msg = 'A path starts with "/".'
            raise InvalidComponent(msg, "value")

        route = RequestPath.normalize(self.value)

        if route != self.value:
            msg = (
                "Write the path as the application sees it, decoded and without "
                f'"//", ".", ".." or a trailing "/": {route}'
            )
            raise InvalidComponent(msg, "value")

        if self.value.count("*") > self.MAX_STARS:
            msg = f'A path pattern may hold at most {self.MAX_STARS} "*".'
            raise InvalidComponent(msg, "value")
