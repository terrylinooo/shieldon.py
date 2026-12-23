"""The admin panel's built frontend, bundled in the package."""

import json
from collections.abc import Iterator
from dataclasses import dataclass
from importlib.resources import files
from importlib.resources.abc import Traversable
from typing import Final, final

# The frontend's build (resources/panel, ``npm run build``), shipped in the
# wheel. A Traversable, as the CAPTCHA scripts are, so a package imported
# from a zip serves it too.
BUILD: Final = files("shieldon.panel").joinpath("static")

_TYPES: Final = {
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".woff2": "font/woff2",
}


@final
@dataclass(frozen=True, slots=True)
class Asset:
    """A built file the panel serves: its bytes, its type and how long it may be cached."""

    body: bytes
    content_type: str
    cache_control: str


@final
class PanelAssets:
    """The admin panel's built frontend, read from Vite's manifest (PHP: Http\\Panel\\PanelAssets).

    The files are built into the package (``BUILD``) and served under
    ``{panel path}/static/``. The entry script and its stylesheets are the
    manifest's for ``src/main.tsx``. Vite names the files under
    ``assets/`` by their content's hash, so they are cached for a year;
    the favicons keep their names and are cached for a day. The manifest
    itself is not served.
    """

    __slots__ = ("_entry", "_files")

    ENTRY: Final = "src/main.tsx"
    MANIFEST: Final = "manifest.json"
    VECTOR_ICON: Final = "favicon.svg"
    ICON: Final = "favicon-32.png"
    TOUCH_ICON: Final = "apple-touch-icon.png"

    def __init__(self, directory: Traversable = BUILD) -> None:
        self._entry = _entry(directory.joinpath(self.MANIFEST))
        # Only the files found here are served, by their exact names: a path
        # from a request never reaches the file system.
        self._files = dict(_walk(directory, ""))
        self._files.pop(self.MANIFEST, None)

    def script(self) -> str | None:
        """The entry script, relative to the build; None when the build is missing."""
        return None if self._entry is None else self._entry[0]

    def styles(self) -> list[str]:
        """The entry's stylesheets, relative to the build."""
        return [] if self._entry is None else list(self._entry[1])

    def get(self, name: str) -> Asset | None:
        """The built file ``name`` (``assets/main-B3xcYvt1.js``); None for any other name."""
        path = self._files.get(name)

        if path is None:
            return None

        immutable = name.startswith("assets/")

        suffix = name[name.rfind(".") :].lower() if "." in name else ""

        return Asset(
            path.read_bytes(),
            _TYPES.get(suffix, "application/octet-stream"),
            "public, max-age=31536000, immutable" if immutable else "public, max-age=86400",
        )


def _walk(folder: Traversable, prefix: str) -> Iterator[tuple[str, Traversable]]:
    """Every file under ``folder``, by its name from the build's root (``assets/main.js``)."""
    if not folder.is_dir():
        return

    for item in folder.iterdir():
        name = prefix + item.name

        if item.is_dir():
            yield from _walk(item, name + "/")
        else:
            yield name, item


def _entry(manifest: Traversable) -> tuple[str, tuple[str, ...]] | None:
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None

    entry = data.get(PanelAssets.ENTRY) if isinstance(data, dict) else None
    file = entry.get("file") if isinstance(entry, dict) else None

    if not isinstance(entry, dict) or not isinstance(file, str):
        return None

    css = entry.get("css")
    styles = tuple(item for item in css if isinstance(item, str)) if isinstance(css, list) else ()

    return file, styles
