"""A SecretBox for tests: "sealed:" and the secret reversed."""

from typing import final

from shieldon.settings.unreadable_secret import UnreadableSecret


@final
class ReversingSecretBox:
    """A ``SecretBox`` for tests: "sealed:" and the secret reversed; nothing else opens."""

    def seal(self, secret: str) -> str:
        return "sealed:" + secret[::-1]

    def open(self, sealed: str) -> str:
        if not sealed.startswith("sealed:"):
            raise UnreadableSecret.sealed_elsewhere()

        return sealed[7:][::-1]
