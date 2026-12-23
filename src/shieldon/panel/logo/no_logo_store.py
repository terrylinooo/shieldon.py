"""A LogoStore that holds no logo."""

from typing import final

from shieldon.branding.logo import Logo


@final
class NoLogoStore:
    """A ``LogoStore`` that holds no logo: the panel shows Shieldon's, or ``logo_url``.

    The default until uploading a logo arrives (a later stage); give
    ``PanelOptions.logo`` a store of your own to serve one meanwhile.
    """

    __slots__ = ()

    def get(self) -> Logo | None:
        return None
