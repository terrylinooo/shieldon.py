"""A LogoStore in a SQL database."""

import base64
from typing import Final, final

from shieldon.branding.invalid_logo import InvalidLogo
from shieldon.branding.logo import Logo
from shieldon.panel.storage.panel_schema import PANEL_TABLES
from shieldon.storage.sql.database import Database

NAME: Final = "panel.logo"


@final
class SqlLogoStore:
    """A ``LogoStore`` in the ``panel_files`` table of ``PanelSchema``.

    One row, ``panel.logo``: the image's media type and its bytes in
    base64, as PHP keeps it in its files table. It is checked again as it
    is read (``Logo.from_bytes()``): a row that is no longer a valid logo
    is none.
    """

    __slots__ = ("_db",)

    def __init__(self, db: Database) -> None:
        self._db = db

    def get(self) -> Logo | None:
        content = self._db.value(f"SELECT content FROM {self._table()} WHERE name = ?", (NAME,))

        if not isinstance(content, str):
            return None

        try:
            return Logo.from_bytes(base64.b64decode(content, validate=True))
        except (ValueError, InvalidLogo):  # binascii.Error is a ValueError
            return None

    def put(self, logo: Logo, now: int) -> None:
        upsert = self._db.dialect.upsert(
            self._table(),
            ["name", "type", "content", "updated_at"],
            ["name"],
            ["type", "content", "updated_at"],
        )
        content = base64.b64encode(logo.bytes).decode("ascii")
        self._db.run(upsert, (NAME, logo.mime_type(), content, now))

    def forget(self) -> None:
        self._db.run(f"DELETE FROM {self._table()} WHERE name = ?", (NAME,))

    def _table(self) -> str:
        return self._db.table("panel_files", PANEL_TABLES)
