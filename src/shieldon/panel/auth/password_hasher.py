"""Hashes and checks the panel's passwords: PBKDF2-HMAC-SHA256 in a PHC string."""

import base64
import hashlib
import hmac
import re
import secrets
from typing import Final, final

_PHC: Final = re.compile(
    r"\$pbkdf2-sha256\$i=([1-9][0-9]{0,8})\$([A-Za-z0-9+/]{22})\$([A-Za-z0-9+/]{43})"
)
_SALT_BYTES: Final = 16
_KEY_BYTES: Final = 32


@final
class PasswordHasher:
    """Hashes and checks the panel's passwords (PHP: Laravel's Hash).

    A hash is the PHC string
    ``$pbkdf2-sha256$i=<iterations>$<salt>$<key>``: PBKDF2-HMAC-SHA256 with
    a 16-byte random salt and a 32-byte key, both in standard base64
    without padding. The three Shieldon ports share the format, so the
    same password and salt give the same string in each.

    ``iterations`` is what new hashes use (600,000 by default, OWASP's
    figure for PBKDF2-HMAC-SHA256). A hash keeps its own count, so a hash
    made with fewer still checks; ``needs_rehash()`` says when to replace
    it, at the next sign-in. A hash with more is kept as it is: a hasher
    set lower by mistake never weakens the hashes already stored. Checks
    compare in constant time.

    A count below DEFAULT_ITERATIONS is for tests only: it makes every
    new hash cheaper to guess.
    """

    __slots__ = ("_iterations",)

    DEFAULT_ITERATIONS: Final = 600_000

    # A stored count above this is refused rather than run: a hash is
    # never that slow on purpose, and checking one would hold a worker.
    MAX_ITERATIONS: Final = 10_000_000

    def __init__(self, iterations: int = DEFAULT_ITERATIONS) -> None:
        """Raise ValueError when ``iterations`` is below 1 or above MAX_ITERATIONS."""
        if isinstance(iterations, bool) or not 1 <= iterations <= self.MAX_ITERATIONS:
            msg = f"iterations must be between 1 and {self.MAX_ITERATIONS}, {iterations} given."
            raise ValueError(msg)

        self._iterations = iterations

    @property
    def iterations(self) -> int:
        return self._iterations

    def hash(self, password: str, salt: bytes | None = None) -> str:
        """The PHC string of ``password``, with a new random salt unless ``salt`` is given.

        ``salt`` is for tests and test vectors; raise ValueError when it is
        not 16 bytes.
        """
        salt = secrets.token_bytes(_SALT_BYTES) if salt is None else salt

        if len(salt) != _SALT_BYTES:
            msg = f"A salt has {_SALT_BYTES} bytes, {len(salt)} given."
            raise ValueError(msg)

        key = _derive(password, salt, self._iterations)

        return f"$pbkdf2-sha256$i={self._iterations}${_b64(salt)}${_b64(key)}"

    def verify(self, password: str, hashed: str) -> bool:
        """Whether ``password`` is the one ``hashed`` was made from.

        False for a string that is not such a hash, or whose count is
        above MAX_ITERATIONS.
        """
        parsed = _parse(hashed)

        if parsed is None:
            return False

        iterations, salt, key = parsed

        return hmac.compare_digest(_derive(password, salt, iterations), key)

    def needs_rehash(self, hashed: str) -> bool:
        """Whether ``hashed`` should be made again: not such a hash, or a lower count.

        Never for a higher count, so a hasher set lower than the one that
        made a hash does not replace it with a weaker one.
        """
        parsed = _parse(hashed)

        return parsed is None or parsed[0] < self._iterations


def _derive(password: str, salt: bytes, iterations: int) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations, _KEY_BYTES)


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii").rstrip("=")


def _parse(hashed: str) -> tuple[int, bytes, bytes] | None:
    match = _PHC.fullmatch(hashed)

    if match is None:
        return None

    iterations = int(match[1])

    if iterations > PasswordHasher.MAX_ITERATIONS:
        return None

    # The pattern holds the lengths, so the padding added makes valid base64.
    return iterations, base64.b64decode(match[2] + "=="), base64.b64decode(match[3] + "=")
