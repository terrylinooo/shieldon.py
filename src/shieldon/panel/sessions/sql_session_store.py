"""A SessionStore in a SQL database."""

from typing import final

from shieldon.panel.sessions.panel_session import PanelSession
from shieldon.panel.storage.panel_schema import PANEL_TABLES
from shieldon.storage.sql.database import Database


@final
class SqlSessionStore:
    """A ``SessionStore`` in a SQL database: the ``panel_sessions`` table of ``PanelSchema``.

    For a server with several processes, which must all see each session.
    Each row holds the session as JSON in ``data``, the signed-in account
    (``account_id``), when it was last written and when it expires.
    """

    __slots__ = ("_db",)

    def __init__(self, db: Database) -> None:
        self._db = db

    def read(self, key: str, now: int) -> PanelSession | None:
        payload = self._db.value(
            f"SELECT data FROM {self._table()} WHERE id = ? AND expires_at > ?", (key, now)
        )

        return PanelSession.from_json(payload) if isinstance(payload, str) else None

    def write(self, key: str, session: PanelSession, now: int) -> None:
        columns = ["id", "account_id", "data", "last_seen_at", "expires_at"]
        upsert = self._db.dialect.upsert(self._table(), columns, ["id"], columns[1:])
        account_id = None if session.sign_in is None else session.sign_in.account_id

        def write() -> None:
            self._db.run(f"DELETE FROM {self._table()} WHERE expires_at <= ?", (now,))
            self._db.run(upsert, (key, account_id, session.to_json(), now, session.expires_at))

        self._db.atomically(write)

    def delete(self, key: str) -> None:
        self._db.run(f"DELETE FROM {self._table()} WHERE id = ?", (key,))

    def _table(self) -> str:
        return self._db.table("panel_sessions", PANEL_TABLES)
