"""An edge setting is malformed."""

from typing import final


@final
class InvalidEdgeSetting(ValueError):
    """An edge setting is malformed.

    A provider's credentials or ids, an address that must never be blocked,
    the cap, or a provider's name. The message says which setting is wrong
    and never quotes a secret, so it is safe to log and to show. ``key``
    names the setting at fault, so a check can point at it without reading
    the message: the key ``EdgeProviders.from_settings()`` reads
    ("cloudflare_api_token", ...) for a provider's setting, the
    constructor's argument ("max_entries", "never_block", ...) otherwise,
    and None for a provider's name.
    """

    def __init__(self, message: str, key: str | None = None) -> None:
        super().__init__(message)
        self.key = key
