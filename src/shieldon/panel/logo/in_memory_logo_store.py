"""A LogoStore in the process's memory."""

from typing import final

from shieldon.branding.logo import Logo


@final
class InMemoryLogoStore:
    """A ``LogoStore`` in this process's memory: the default, for tests and a single process.

    Lost when the process ends, and each worker process keeps its own:
    ``SqlLogoStore`` (``build()`` gives it on a SQL database) keeps it for
    every one.
    """

    __slots__ = ("_logo",)

    def __init__(self, logo: Logo | None = None) -> None:
        self._logo = logo

    def get(self) -> Logo | None:
        return self._logo

    def put(self, logo: Logo, now: int) -> None:
        self._logo = logo

    def forget(self) -> None:
        self._logo = None
