"""RSASSA-PKCS1-v1_5 signing with SHA-256 from a PEM private key, in pure Python (internal).

What GoogleServiceAccount asked of openssl_sign() in PHP: Python's standard
library has no RSA. The key is read from PEM, PKCS #8 ("BEGIN PRIVATE
KEY", as Google's service-account keys hold it) or PKCS #1 ("BEGIN RSA
PRIVATE KEY"), unencrypted, and checked for consistency. A signature
(RFC 8017, section 8.2.1) is made with the Chinese remainder theorem on a
blinded message, so the time it takes does not depend on the message
being signed (blinding with a fresh random factor from ``secrets`` keeps
the private operation from working on values an observer knows). It is
not constant-time in the private exponent: Python's ``pow()`` is not, but
that time does not change from one message to the next. The signature is
checked with the public key before it is returned, so a computing fault
never hands out a signature that leaks the key.
"""

import base64
import binascii
import hashlib
import math
import re
import secrets
from dataclasses import dataclass
from typing import Final, NoReturn, final

_PEM: Final = re.compile(
    r"-----BEGIN (RSA |)PRIVATE KEY-----([A-Za-z0-9+/=\s]+)-----END \1PRIVATE KEY-----"
)
# rsaEncryption, 1.2.840.113549.1.1.1, as DER content.
_RSA_ENCRYPTION: Final = bytes.fromhex("2a864886f70d010101")
# The DER DigestInfo of SHA-256 before the digest (RFC 8017, section 9.2, note 1).
_SHA256_PREFIX: Final = bytes.fromhex("3031300d060960864801650304020105000420")
# Smallest modulus that holds a padded SHA-256 DigestInfo: 51 + 11 bytes.
_MIN_BITS: Final = 512

_SEQUENCE: Final = 0x30
_INTEGER: Final = 0x02
_OCTET_STRING: Final = 0x04
_NULL: Final = 0x05
_OID: Final = 0x06


@final
class _Malformed(ValueError):
    """The DER does not hold what is expected."""


@final
@dataclass(frozen=True, slots=True, repr=False)
class RsaPrivateKey:
    """An RSA private key with its CRT parameters. Never printed nor pickled."""

    n: int
    e: int
    d: int
    p: int
    q: int
    dp: int
    dq: int
    qinv: int

    def __repr__(self) -> str:
        return "RsaPrivateKey('[redacted]')"

    def __reduce_ex__(self, protocol: object) -> NoReturn:
        msg = "A private key is not serialized."
        raise TypeError(msg)

    def sign_sha256(self, message: bytes) -> bytes:
        """The RSASSA-PKCS1-v1_5 signature of ``message`` with SHA-256."""
        size = (self.n.bit_length() + 7) // 8
        digest_info = _SHA256_PREFIX + hashlib.sha256(message).digest()
        encoded = b"\x00\x01" + b"\xff" * (size - len(digest_info) - 3) + b"\x00" + digest_info
        m = int.from_bytes(encoded)

        blind = _blinding_factor(self.n)
        blinded = m * pow(blind, self.e, self.n) % self.n
        s1 = pow(blinded % self.p, self.dp, self.p)
        s2 = pow(blinded % self.q, self.dq, self.q)
        signature = (s2 + (self.qinv * (s1 - s2) % self.p) * self.q) * pow(blind, -1, self.n)
        signature %= self.n

        if pow(signature, self.e, self.n) != m:
            msg = "The RSA signature did not verify."
            raise ArithmeticError(msg)

        return signature.to_bytes(size)


def load_private_key(pem: str) -> RsaPrivateKey | None:
    """The RSA key in ``pem``, or None when it holds no readable, consistent one."""
    match = _PEM.search(pem)

    if match is None:
        return None

    try:
        der = base64.b64decode("".join(match.group(2).split()), validate=True)
        key = _pkcs1(der) if match.group(1) else _pkcs1(_pkcs8(der))
    except (_Malformed, binascii.Error):
        return None

    return key if _consistent(key) else None


def _pkcs8(der: bytes) -> bytes:
    """The RSAPrivateKey a PKCS #8 PrivateKeyInfo wraps (RFC 5208)."""
    info = _Reader(_whole(der, _SEQUENCE))
    version = info.integer()

    if version not in {0, 1}:
        raise _Malformed

    algorithm = _Reader(info.take(_SEQUENCE))

    if algorithm.take(_OID) != _RSA_ENCRYPTION:
        raise _Malformed

    if not algorithm.done() and algorithm.take(_NULL) != b"":
        raise _Malformed

    if not algorithm.done():
        raise _Malformed

    return info.take(_OCTET_STRING)


def _pkcs1(der: bytes) -> RsaPrivateKey:
    """An RSAPrivateKey (RFC 8017, appendix A.1.2), two primes."""
    key = _Reader(_whole(der, _SEQUENCE))

    if key.integer() != 0:
        raise _Malformed

    n, e, d, p, q, dp, dq, qinv = (key.integer() for _ in range(8))

    if not key.done():
        raise _Malformed

    return RsaPrivateKey(n, e, d, p, q, dp, dq, qinv)


def _consistent(key: RsaPrivateKey) -> bool:
    if key.n.bit_length() < _MIN_BITS or min(key.e, key.d, key.p, key.q) < 2:
        return False

    lcm = math.lcm(key.p - 1, key.q - 1)

    return (
        key.p * key.q == key.n
        and key.e * key.d % lcm == 1
        and key.dp == key.d % (key.p - 1)
        and key.dq == key.d % (key.q - 1)
        and key.qinv * key.q % key.p == 1
    )


def _blinding_factor(n: int) -> int:
    while True:
        factor = secrets.randbelow(n - 2) + 2

        if math.gcd(factor, n) == 1:
            return factor


def _whole(der: bytes, tag: int) -> bytes:
    """The content of the one element ``der`` holds, of type ``tag``."""
    reader = _Reader(der)
    content = reader.take(tag)

    if not reader.done():
        raise _Malformed

    return content


@final
class _Reader:
    """Reads DER elements one after the other."""

    __slots__ = ("_data", "_offset")

    def __init__(self, data: bytes) -> None:
        self._data = data
        self._offset = 0

    def done(self) -> bool:
        return self._offset == len(self._data)

    def take(self, tag: int) -> bytes:
        """The content of the next element, which must be of type ``tag``."""
        if self._byte() != tag:
            raise _Malformed

        length = self._byte()

        if length & 0x80:
            count = length & 0x7F

            if count == 0 or count > 4:
                raise _Malformed

            length = int.from_bytes(self._bytes(count))

        return self._bytes(length)

    def integer(self) -> int:
        content = self.take(_INTEGER)

        if content == b"" or content[0] & 0x80:
            raise _Malformed

        return int.from_bytes(content)

    def _byte(self) -> int:
        return self._bytes(1)[0]

    def _bytes(self, count: int) -> bytes:
        end = self._offset + count

        if end > len(self._data):
            raise _Malformed

        chunk = self._data[self._offset : end]
        self._offset = end

        return chunk
