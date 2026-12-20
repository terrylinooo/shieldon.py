"""A SettingsRepository in a SQL database."""

from collections.abc import Mapping
from typing import final

from shieldon.storage.setting_values import SettingValues
from shieldon.storage.sql.database import Database


@final
class SqlSettingsRepository:
    """A ``SettingsRepository`` in a SQL database, one row per key, values as JSON.

    PHP: PdoSettingsRepository.
    """

    __slots__ = ("_db",)

    def __init__(self, db: Database) -> None:
        self._db = db

    def all(self) -> dict[str, object]:
        values: dict[str, object] = {}

        for row in self._db.rows(f"SELECT name, value FROM {self._table()}"):
            name, value = row["name"], row["value"]
            if isinstance(name, str) and isinstance(value, str):
                values[name] = SettingValues.decode(value)

        return dict(sorted(values.items()))

    def get(self, key: str, default: object = None) -> object:
        value = self._db.value(
            f"SELECT value FROM {self._table()} WHERE name = ?", (SettingValues.check_key(key),)
        )

        return SettingValues.decode(value) if isinstance(value, str) else default

    def put(self, values: Mapping[str, object]) -> None:
        encoded = SettingValues.encode_all(values)

        if not encoded:
            return

        sql = self._db.dialect.upsert(self._table(), ["name", "value"], ["name"], ["value"])

        def write() -> None:
            for key, text in encoded.items():
                self._db.run(sql, (key, text))

        self._db.atomically(write)

    def forget(self, *keys: str) -> None:
        checked = [SettingValues.check_key(key) for key in keys]

        if not checked:
            return

        self._db.run(
            f"DELETE FROM {self._table()} WHERE name IN ({', '.join('?' for _ in checked)})",
            checked,
        )

    def _table(self) -> str:
        return self._db.table("settings")
