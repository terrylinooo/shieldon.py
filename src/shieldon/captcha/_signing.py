"""The HMAC the CAPTCHA drivers sign their tokens with (internal)."""

import base64
import hashlib
import hmac

from shieldon import _php


def mac(secret: bytes, domain: str, *values: str) -> str:
    """HMAC-SHA256 over the values joined by new lines, in base64url without padding."""
    digest = hmac.new(
        secret, _php.utf8_bytes("\n".join((domain, *values))), hashlib.sha256
    ).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
