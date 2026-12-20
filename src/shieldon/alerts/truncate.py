"""Shortens a message to a chat service's limit."""

from typing import final


@final
class Truncate:
    """Shortens a message to a chat service's limit, ending it with "…".

    The limit counts characters, or UTF-16 code units for services that
    count like JavaScript (Telegram), where a character outside the Basic
    Multilingual Plane (an emoji) counts twice. Text that is not valid
    UTF-8 (a string holding lone surrogates, as ``surrogateescape`` decodes
    stray bytes) is cut by bytes, as PHP cuts it.

    Internal to Shieldon: not covered by semantic versioning.
    """

    @staticmethod
    def to(text: str, limit: int, utf16: bool = False) -> str:
        """``text`` cut to ``limit`` (PHP's ``$max``); the senders' limits are in the thousands.

        Below three, text that is not UTF-8 comes out as "...".
        """
        try:
            text.encode("utf-8")
        except UnicodeEncodeError:
            raw = text.encode("utf-8", "surrogateescape")
            if len(raw) <= limit:
                return text
            return raw[: max(0, limit - 3)].decode("utf-8", "surrogateescape") + "..."

        length = 0
        kept: list[str] = []

        for char in text:
            length += 2 if utf16 and ord(char) > 0xFFFF else 1

            if length > limit:
                return "".join(kept) + "…"

            if length < limit:
                kept.append(char)

        return text
