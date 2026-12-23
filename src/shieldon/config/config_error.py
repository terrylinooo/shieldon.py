"""A configuration that cannot be built."""

from typing import final


@final
class ConfigError(ValueError):
    """A configuration that cannot be built: a key is missing, of the wrong type or refused.

    The message names the key at fault in its dotted form
    ("database.connection is required for driver mysql"), and the
    environment variable it came from when it came from one; ``key`` is
    that dotted key, so a check can point at it without reading the
    message. A message never quotes a secret.
    """

    def __init__(self, message: str, key: str) -> None:
        super().__init__(message)
        self.key = key

    def __reduce__(self) -> tuple[type["ConfigError"], tuple[str, str]]:
        return type(self), (str(self), self.key)
