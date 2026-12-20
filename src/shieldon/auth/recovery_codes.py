"""Single-use codes that stand in for a lost authenticator."""

import hashlib
import hmac
import secrets
from collections.abc import Sequence
from typing import Final, final

from shieldon import _php

_ALPHABET: Final = "abcdefghjkmnpqrstuvwxyz23456789"


@final
class RecoveryCodes:
    """Single-use codes that stand in for a lost authenticator.

    Shown once, kept only as SHA-256 hashes. Each is 10 characters from an
    alphabet without look-alikes (about 49 bits), written "abcde-fghjk"; a
    slow hash adds nothing at that length.
    """

    COUNT: Final = 10

    @staticmethod
    def generate(count: int = COUNT) -> list[str]:
        codes: list[str] = []

        while len(codes) < count:
            code = "".join(secrets.choice(_ALPHABET) for _ in range(10))
            codes.append(f"{code[:5]}-{code[5:]}")

        return codes

    @staticmethod
    def hash(code: str) -> str:
        """The hash to store: the code without case, spaces or dashes."""
        normalized = _php.lower(code.replace(" ", "").replace("-", ""))
        return hashlib.sha256(normalized.encode("utf-8", "surrogateescape")).hexdigest()

    @staticmethod
    def hash_all(codes: Sequence[str]) -> list[str]:
        return [RecoveryCodes.hash(code) for code in codes]

    @staticmethod
    def redeem(hashes: Sequence[str], code: str) -> list[str] | None:
        """The hashes left once ``code`` is used, or None when ``code`` is not one of them."""
        given = RecoveryCodes.hash(code).encode()
        left: list[str] = []
        found = False

        for stored in hashes:
            if not found and hmac.compare_digest(stored.encode("utf-8", "surrogateescape"), given):
                found = True
                continue
            left.append(stored)

        return left if found else None
