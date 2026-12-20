"""A setting value, or a change of settings, that is refused."""

from typing import final


@final
class InvalidSetting(ValueError):
    """A setting value, or a change of settings, that is refused.

    ``key`` names the setting at fault when there is one, so a form can show
    the message next to its field without reading the message.
    """

    def __init__(self, message: str, key: str | None = None) -> None:
        super().__init__(message)
        self.key = key
