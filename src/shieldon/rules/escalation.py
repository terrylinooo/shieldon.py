"""When a temporary ban becomes a permanent one."""

from dataclasses import dataclass
from typing import final


@final
@dataclass(frozen=True, slots=True)
class Escalation:
    """When a temporary ban becomes a permanent one (2.x "failed attempts in a row").

    A temporarily banned visitor who keeps sending requests, each at most
    ``within`` seconds after the previous one, is a script rather than a
    person reading a challenge page. After ``attempts`` such requests the
    ban becomes permanent. A pause longer than ``reset_after`` seconds
    starts the count over. 2.x defaults: 10 attempts, 5 seconds, 1800
    seconds; 2.x left escalation off unless configured, and so does 3.x.

    ``attempts`` includes the request that triggers the escalation: with 10,
    the 10th quick request after the ban is denied. 2.x compared its buffer
    with the count before the current request, so its buffer of 10 denied
    the 11th; set 11 here for the exact 2.x threshold.

    A permanent ban has no expiry. Shared IP addresses (NAT, offices,
    mobile carriers) and pages that fire many requests at once can reach
    the threshold without any script involved.
    """

    attempts: int = 10
    within: int = 5
    reset_after: int = 1800

    def __post_init__(self) -> None:
        """Raise ValueError when a value is below one or ``reset_after`` is below ``within``."""
        for name, value in (
            ("attempts", self.attempts),
            ("within", self.within),
            ("reset_after", self.reset_after),
        ):
            if value < 1:
                msg = f"Escalation {name} must be at least 1, {value} given."
                raise ValueError(msg)

        if self.reset_after < self.within:
            msg = "Escalation reset_after must not be shorter than within."
            raise ValueError(msg)
