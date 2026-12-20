"""Why a ban was left out of what an edge firewall is told to block."""

from enum import StrEnum


class EdgeExclusion(StrEnum):
    """Why a ban was left out of what an edge firewall is told to block."""

    RESERVED = "reserved"
    NEVER_BLOCK = "never_block"
    ALLOWED = "allowed"
    TRUSTED_BOT = "trusted_bot"
    UNSUPPORTED = "unsupported"
