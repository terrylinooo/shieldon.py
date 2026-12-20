"""A stored secret that cannot be opened."""

from typing import Self, final


@final
class UnreadableSecret(RuntimeError):
    """A stored secret that cannot be opened.

    It was sealed with another key (the encryption key was rotated, say) or
    altered, and must be entered again; or there is no SecretBox to open it
    with. The message names the setting, never the value.
    """

    def __init__(self, message: str, key: str | None = None) -> None:
        """Use ``sealed_elsewhere()`` or ``no_box()``; the message is theirs."""
        super().__init__(message)
        self.key = key

    @classmethod
    def sealed_elsewhere(
        cls, key: str | None = None, previous: BaseException | None = None
    ) -> Self:
        """The SecretBox could not open it: another key sealed it, or it was altered.

        ``previous`` becomes the exception's ``__cause__``.
        """
        error = cls(
            f"{_name(key)} was stored encrypted with another key (was the encryption key, "
            "APP_KEY in Laravel, changed?) or altered: enter it again.",
            key,
        )
        error.__cause__ = previous

        return error

    @classmethod
    def no_box(cls, key: str) -> Self:
        return cls(f"{_name(key)} is stored sealed and needs a SecretBox to be opened.", key)

    def for_key(self, key: str) -> "UnreadableSecret":
        """The same failure, naming the setting."""
        return UnreadableSecret.sealed_elsewhere(key, self.__cause__)


def _name(key: str | None) -> str:
    return "A stored secret" if key is None else f'Setting "{key}"'
