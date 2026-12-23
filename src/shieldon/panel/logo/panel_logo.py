"""Which logo the admin panel shows at the top left."""

import re
from typing import Final, TypedDict, final

from shieldon.branding.logo import Logo
from shieldon.panel.logo.logo_store import LogoStore

_HTTP_URL: Final = re.compile(r"https?://\S+", re.IGNORECASE)
_PATH: Final = re.compile(r"/(?!/)\S*")


class LogoState(TypedDict):
    """The contract's ``LogoState``."""

    url: str | None
    custom: bool
    max_bytes: int


@final
class PanelLogo:
    """Which logo the admin panel shows at the top left (PHP: Http\\Panel\\PanelLogo).

    The uploaded one, else ``logo_url``, else Shieldon's own (url None).
    ``logo_url`` is an http(s) URL or a path from the site's root
    (``/static/logo.svg``); anything else (``javascript:``, ``data:``,
    ``//host``) is ignored.
    """

    __slots__ = ("_base", "_configured", "_store")

    def __init__(self, store: LogoStore, base_path: str, logo_url: str | None = None) -> None:
        self._store = store
        self._base = base_path
        self._configured = _configured(logo_url)

    def state(self) -> LogoState:
        logo = self._stored()

        return {
            "url": self._configured if logo is None else f"{self._base}/logo?v={logo.version()}",
            "custom": logo is not None,
            "max_bytes": Logo.MAX_BYTES,
        }

    def _stored(self) -> Logo | None:
        """A logo that cannot be read must not take the whole panel down: Shieldon's stands in."""
        try:
            return self._store.get()
        except Exception:
            return None

    @staticmethod
    def default_state() -> LogoState:
        """What a guest is told: Shieldon's own logo."""
        return {"url": None, "custom": False, "max_bytes": Logo.MAX_BYTES}


def _configured(url: str | None) -> str | None:
    url = (url or "").strip()

    if _HTTP_URL.fullmatch(url) or _PATH.fullmatch(url):
        return url

    return None
