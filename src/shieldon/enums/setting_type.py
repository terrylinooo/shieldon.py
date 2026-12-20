"""The kinds of value an editable setting holds."""

from enum import StrEnum


class SettingType(StrEnum):
    """The kinds of value an editable setting holds."""

    BOOL = "bool"
    INT = "int"
    NULLABLE_INT = "nullable_int"
    STRING = "string"
    NULLABLE_STRING = "nullable_string"
    STRINGS = "strings"
    IP_RANGES = "ip_ranges"
    NAMES = "names"
    SECRET = "secret"  # noqa: S105 -- a kind of setting, not a password
