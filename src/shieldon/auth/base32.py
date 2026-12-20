"""RFC 4648 base32, the alphabet authenticator apps read TOTP secrets in."""

import base64
from typing import Final, final

from shieldon import _php

_ALPHABET: Final = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"


@final
class Base32:
    """RFC 4648 base32, the alphabet authenticator apps read TOTP secrets in.

    Encodes without padding; decodes either way, in any case, ignoring
    spaces (as a secret typed by hand comes).
    """

    @staticmethod
    def encode(data: bytes) -> str:
        return base64.b32encode(data).decode("ascii").rstrip("=")

    @staticmethod
    def decode(text: str) -> bytes:
        """Raise ValueError when ``text`` is not base32.

        Bits left over after the last whole byte are dropped, whatever the
        length of the text.
        """
        text = _php.upper(text.replace(" ", "")).rstrip("=")

        if not text or any(char not in _ALPHABET for char in text):
            msg = "Not a base32 string."
            raise ValueError(msg)

        bits = len(text) * 5
        value = 0
        for char in text:
            value = (value << 5) | _ALPHABET.index(char)

        whole = bits // 8
        return (value >> (bits - whole * 8)).to_bytes(whole)
