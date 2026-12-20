"""Seals the credentials stored as settings."""

from typing import Protocol


class SecretBox(Protocol):
    """Seals the credentials stored as settings (``SettingType.SECRET``).

    The settings store and its cache hold them encrypted, and the box opens
    them again for the code that needs them. An application seals with its
    own authenticated encryption, keyed by a secret of its own.
    """

    def seal(self, secret: str) -> str:
        """The secret, encrypted and authenticated, as a string a settings store keeps."""

    def open(self, sealed: str) -> str:
        """The secret sealed by ``seal()``.

        Raises ``UnreadableSecret`` when it was sealed with another key or
        altered; its message never holds the value.
        """
