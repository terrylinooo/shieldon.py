"""Whether a component built in the panel needs every condition to hold, or one."""

from enum import StrEnum


class ComponentMatch(StrEnum):
    """Whether a component built in the panel needs every condition to hold, or one."""

    ALL = "all"
    ANY = "any"
