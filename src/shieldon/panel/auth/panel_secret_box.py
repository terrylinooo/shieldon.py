"""Seals the admin panel's secrets with its secret key, from the standard library alone."""

import base64
import binascii
import hashlib
import hmac
import secrets
from typing import Final, final

from shieldon.settings.unreadable_secret import UnreadableSecret

_PREFIX: Final = "v1."
_NONCE: Final = 16
_TAG: Final = 32
_BLOCK: Final = 32


@final
class PanelSecretBox:
    """A ``SecretBox`` keyed by ``PanelOptions.secret_key``: the panel seals TOTP secrets with it.

    The standard library has no cipher, so this is encrypt-then-MAC built
    on HMAC-SHA256 alone: two keys are derived from the secret key (one to
    encrypt, one to authenticate); a fresh 16-byte random nonce per seal;
    the key stream is HMAC-SHA256(encryption key, nonce || block counter),
    a PRF in counter mode, XORed with the secret; the tag is
    HMAC-SHA256(authentication key, "v1" || nonce || cipher text), checked
    in constant time before anything is decrypted. Sealed, a secret is
    ``v1.`` and the URL-safe base64 of nonce, cipher text and tag.

    A secret sealed with another key, or altered, raises
    ``UnreadableSecret`` and is never half-read. Changing the secret key
    makes every sealed secret unreadable: the accounts' second factors
    then have to be set up again.
    """

    __slots__ = ("_encrypt", "_sign")

    def __init__(self, secret_key: str) -> None:
        key = secret_key.encode("utf-8")
        self._encrypt = hmac.new(key, b"shieldon-panel/secret-box/encrypt", hashlib.sha256).digest()
        self._sign = hmac.new(key, b"shieldon-panel/secret-box/sign", hashlib.sha256).digest()

    def seal(self, secret: str) -> str:
        nonce = secrets.token_bytes(_NONCE)
        sealed = self._xor(nonce, secret.encode("utf-8"))
        tag = self._tag(nonce, sealed)

        return _PREFIX + base64.urlsafe_b64encode(nonce + sealed + tag).decode("ascii")

    def open(self, sealed: str) -> str:
        """The secret ``seal()`` sealed; UnreadableSecret for anything else."""
        if not sealed.startswith(_PREFIX):
            raise UnreadableSecret.sealed_elsewhere()

        try:
            raw = base64.urlsafe_b64decode(sealed[len(_PREFIX) :].encode("ascii"))
        except (binascii.Error, UnicodeEncodeError, ValueError) as error:
            raise UnreadableSecret.sealed_elsewhere(previous=error) from error

        if len(raw) < _NONCE + _TAG:
            raise UnreadableSecret.sealed_elsewhere()

        nonce, body, tag = raw[:_NONCE], raw[_NONCE:-_TAG], raw[-_TAG:]

        if not hmac.compare_digest(tag, self._tag(nonce, body)):
            raise UnreadableSecret.sealed_elsewhere()

        try:
            return self._xor(nonce, body).decode("utf-8")
        except UnicodeDecodeError as error:  # only a sealer with the same keys wrote it
            raise UnreadableSecret.sealed_elsewhere(previous=error) from error

    def _xor(self, nonce: bytes, data: bytes) -> bytes:
        stream = b"".join(
            hmac.new(self._encrypt, nonce + block.to_bytes(8), hashlib.sha256).digest()
            for block in range((len(data) + _BLOCK - 1) // _BLOCK)
        )

        return bytes(a ^ b for a, b in zip(data, stream, strict=False))

    def _tag(self, nonce: bytes, body: bytes) -> bytes:
        return hmac.new(self._sign, b"v1" + nonce + body, hashlib.sha256).digest()
