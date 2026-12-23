"""A TwoFactorPolicyStore in a SQL database."""

import json
from collections.abc import Sequence
from typing import Final, final

from shieldon.enums.role import Role
from shieldon.panel.storage.panel_schema import PANEL_TABLES
from shieldon.storage.sql.database import Database

NAME: Final = "panel.two-factor-policy"


@final
class SqlTwoFactorPolicyStore:
    """A ``TwoFactorPolicyStore`` in the ``panel_files`` table of ``PanelSchema``.

    One row, ``panel.two-factor-policy``, holding the roles as a JSON list,
    as PHP keeps it in its files table. Anything unreadable there is no role.
    """

    __slots__ = ("_db",)

    def __init__(self, db: Database) -> None:
        self._db = db

    def roles(self) -> list[Role]:
        content = self._db.value(f"SELECT content FROM {self._table()} WHERE name = ?", (NAME,))

        try:
            stored = json.loads(content) if isinstance(content, str) else []
        except ValueError:
            stored = []

        chosen = stored if isinstance(stored, list) else []

        return [role for role in Role if role.value in chosen]

    def put(self, roles: Sequence[Role], now: int) -> None:
        content = json.dumps([role.value for role in Role if role in roles])
        upsert = self._db.dialect.upsert(
            self._table(),
            ["name", "type", "content", "updated_at"],
            ["name"],
            ["type", "content", "updated_at"],
        )
        self._db.run(upsert, (NAME, "application/json", content, now))

    def _table(self) -> str:
        return self._db.table("panel_files", PANEL_TABLES)
