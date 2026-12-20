"""What the firewall decides to do with a visitor."""

from enum import StrEnum


class Action(StrEnum):
    """What the firewall decides to do with a visitor."""

    ALLOW = "allow"
    DENY = "deny"
    CHALLENGE = "challenge"
    QUEUE = "queue"
