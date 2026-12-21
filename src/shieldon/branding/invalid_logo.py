"""A file refused as a logo."""

from typing import final

from shieldon.enums.logo_problem import LogoProblem


@final
class InvalidLogo(ValueError):
    """A file refused as a logo. ``problem`` says why without parsing the message."""

    def __init__(self, problem: LogoProblem, message: str) -> None:
        super().__init__(message)
        self.problem = problem

    def __reduce__(self) -> tuple[type["InvalidLogo"], tuple[LogoProblem, str]]:
        """Pickled with its problem, not from ``args`` (the message alone)."""
        return (InvalidLogo, (self.problem, str(self)))
