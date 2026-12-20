"""What part of the request a condition of a component reads."""

from enum import StrEnum

from shieldon.enums.condition_operator import ConditionOperator


class ConditionField(StrEnum):
    """What part of the request a condition of a component reads.

    PATH is the path, decoded, with a leading slash and without the query
    string; METHOD the HTTP method, such as GET; HEADER a header, by name;
    IP the client IP, against an address or a CIDR range.
    """

    PATH = "path"
    METHOD = "method"
    HEADER = "header"
    USER_AGENT = "user_agent"
    IP = "ip"

    def operators(self) -> list[ConditionOperator]:
        """The operators this field takes; the first is the one a form offers first."""
        match self:
            case ConditionField.PATH:
                return [ConditionOperator.PREFIX, ConditionOperator.EQUALS, ConditionOperator.GLOB]
            case ConditionField.METHOD:
                return [ConditionOperator.EQUALS]
            case ConditionField.HEADER:
                return [
                    ConditionOperator.PRESENT,
                    ConditionOperator.EQUALS,
                    ConditionOperator.CONTAINS,
                ]
            case ConditionField.USER_AGENT:
                return [ConditionOperator.CONTAINS, ConditionOperator.EQUALS]
            case ConditionField.IP:
                return [ConditionOperator.IN_RANGE]
