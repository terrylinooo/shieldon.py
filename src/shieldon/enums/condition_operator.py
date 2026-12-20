"""How a condition of a component compares the part of the request it reads."""

from enum import StrEnum


class ConditionOperator(StrEnum):
    """How a condition of a component compares the part of the request it reads.

    None of them takes a regular expression, so no condition can be slow to
    match whatever the request holds.
    """

    EQUALS = "equals"
    PREFIX = "prefix"
    GLOB = "glob"
    CONTAINS = "contains"
    PRESENT = "present"
    IN_RANGE = "in_range"
