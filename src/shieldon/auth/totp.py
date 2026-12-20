"""Time-based one-time passwords (RFC 6238)."""

import hmac
import re
import secrets
from typing import Final, final
from urllib.parse import quote

from shieldon.auth.base32 import Base32


@final
class Totp:
    """Time-based one-time passwords (RFC 6238 over RFC 4226 HOTP).

    30-second steps, 6 digits, HMAC-SHA-1, which every authenticator app
    reads.

    ``verify()`` accepts the step before and after the current one, for a
    clock a little off, and only a step later than the last one used, so a
    code cannot be replayed: store the step it returns.
    """

    PERIOD: Final = 30
    DIGITS: Final = 6
    # Steps accepted on either side of the current one.
    WINDOW: Final = 1
    # 160 bits, the length RFC 4226 recommends for SHA-1.
    SECRET_BYTES: Final = 20

    @staticmethod
    def secret() -> str:
        """A new secret, base32 as authenticator apps take it."""
        return Base32.encode(secrets.token_bytes(Totp.SECRET_BYTES))

    @staticmethod
    def step(time: int) -> int:
        """The step of a Unix time (rounded toward zero, as PHP's intdiv())."""
        step = abs(time) // Totp.PERIOD
        return step if time >= 0 else -step

    @staticmethod
    def at(key: bytes, step: int, digits: int = DIGITS) -> str:
        """The code for ``step`` from the raw key (RFC 4226 section 5.3)."""
        counter = (step & 0xFFFF_FFFF_FFFF_FFFF).to_bytes(8)
        digest = hmac.new(key, counter, "sha1").digest()
        offset = digest[19] & 0x0F
        value = int.from_bytes(digest[offset : offset + 4]) & 0x7FFF_FFFF

        return str(value % 10**digits).zfill(digits)

    @staticmethod
    def code(secret: str, time: int) -> str:
        """The code for a base32 secret at a Unix time.

        Raises ValueError when ``secret`` is not base32.
        """
        return Totp.at(Base32.decode(secret), Totp.step(time))

    @staticmethod
    def verify(secret: str, code: str, time: int, last_step: int | None = None) -> int | None:
        """The step ``code`` belongs to, or None when it matches none.

        Within the window around ``time`` and later than ``last_step``.
        Spaces in the code are ignored. Raises ValueError when ``secret`` is
        not base32.
        """
        code = code.replace(" ", "")

        if _CODE.fullmatch(code) is None:
            return None

        key = Base32.decode(secret)
        current = Totp.step(time)
        found = None

        # Every step in the window is compared, so the time taken does not
        # say which one matched.
        for step in range(current - Totp.WINDOW, current + Totp.WINDOW + 1):
            matches = hmac.compare_digest(Totp.at(key, step).encode(), code.encode())
            if matches and (last_step is None or step > last_step) and found is None:
                found = step

        return found

    @staticmethod
    def uri(secret: str, issuer: str, account: str) -> str:
        """The otpauth:// URI an authenticator app reads from a QR code.

        It holds the secret: show it on the setup screen only, never log it.
        """
        query = "&".join(
            f"{_encode(name)}={_encode(value)}"
            for name, value in (
                ("secret", secret),
                ("issuer", issuer),
                ("algorithm", "SHA1"),
                ("digits", str(Totp.DIGITS)),
                ("period", str(Totp.PERIOD)),
            )
        )
        return f"otpauth://totp/{_encode(issuer)}:{_encode(account)}?{query}"


_CODE: Final = re.compile(rf"[0-9]{{{Totp.DIGITS}}}")


def _encode(value: str) -> str:
    """PHP's rawurlencode() (RFC 3986): everything but letters, digits and "-._~"."""
    return quote(value, safe="-._~")
