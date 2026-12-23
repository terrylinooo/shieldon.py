"""How one of the System page's health checks came out."""

from enum import StrEnum


class HealthStatus(StrEnum):
    """How one of the System page's health checks came out (PHP: Laravel\\Enums\\HealthStatus)."""

    OK = "ok"
    WARN = "warn"
    FAIL = "fail"
    SKIP = "skip"
