"""Where the admin panel's uploaded logo is kept."""

from typing import Protocol

from shieldon.branding.logo import Logo


class LogoStore(Protocol):
    """Where the admin panel's uploaded logo is kept (PHP: Laravel\\Storage\\LogoStore).

    The Settings page uploads one (``put``) and brings the default back
    (``forget``); ``GET /logo`` serves what ``get`` gives.
    """

    def get(self) -> Logo | None:
        """The uploaded logo; None for none, or for a stored one that is no longer valid."""
        ...

    def put(self, logo: Logo, now: int) -> None:
        """Keep ``logo`` in place of any other; ``now`` is a Unix timestamp."""
        ...

    def forget(self) -> None:
        """Drop the uploaded logo, if any."""
        ...
