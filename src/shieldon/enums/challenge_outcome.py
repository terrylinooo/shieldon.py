"""What came of a visitor's answer to a challenge."""

from enum import StrEnum


class ChallengeOutcome(StrEnum):
    """What came of a visitor's answer to a challenge."""

    PASSED = "passed"
    FAILED = "failed"
    DENIED = "denied"
