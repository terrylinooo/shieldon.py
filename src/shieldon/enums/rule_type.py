"""What a stored rule does to the visitors of its IP address."""

from enum import StrEnum


class RuleType(StrEnum):
    """What a stored rule does to the visitors of its IP address.

    ALLOW lets the visitor through and skips every later stage (2.x action 1);
    DENY refuses it (2.x action 0); TEMPORARY_DENY challenges it, passing the
    challenge lifts the ban and repeated attempts while banned escalate it to
    DENY (2.x action 2).
    """

    ALLOW = "allow"
    DENY = "deny"
    TEMPORARY_DENY = "temporary_deny"
