"""Where the admin panel's uploaded logo is kept."""

from typing import Protocol

from shieldon.branding.logo import Logo


class LogoStore(Protocol):
    """Where the admin panel's uploaded logo is kept (PHP: Laravel\\Storage\\LogoStore).

    Reading is all the panel does with it so far; uploading a logo on the
    Settings screen comes in a later stage, with ``put`` and ``forget``.
    """

    def get(self) -> Logo | None:
        """The uploaded logo; None for none."""
        ...
