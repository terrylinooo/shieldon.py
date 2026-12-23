"""Which second factor passed."""

from enum import StrEnum


class TwoFactorMethod(StrEnum):
    """Which second factor passed (PHP: Laravel\\Enums\\TwoFactorMethod).

    The audit log records it, never the code itself.
    """

    TOTP = "totp"
    RECOVERY_CODE = "recovery_code"
