"""An EdgeStateRepository in a SQL database."""

from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime
from typing import Final, final

from shieldon.clock.timestamp import Timestamp
from shieldon.edge.edge_sync_record import EdgeSyncRecord
from shieldon.edge.edge_sync_result import EdgeSyncResult
from shieldon.storage.edge_state_values import EdgeStateValues
from shieldon.storage.sql.database import Database

_COLUMNS: Final = (
    "name",
    "provider",
    "synced_at",
    "added",
    "removed",
    "unchanged",
    "duplicates",
    "over_cap",
    "held",
    "excluded",
    "error",
)


@final
class SqlEdgeStateRepository:
    """An ``EdgeStateRepository`` in a SQL database (PHP: PdoEdgeStateRepository).

    One row per provider in "edge_syncs", one per entry a provider holds in
    "edge_entries". The entries are brought to the new set by their
    difference, so a run that changed nothing writes nothing but its
    summary.
    """

    __slots__ = ("_db",)

    def __init__(self, db: Database) -> None:
        self._db = db

    def record(self, result: EdgeSyncResult, at: datetime) -> None:
        name = EdgeStateValues.check_name(result.name)

        if result.dry_run:
            return

        record = EdgeSyncRecord.from_result(result, at)
        sql = self._db.dialect.upsert(
            self._db.table("edge_syncs"), _COLUMNS, ["name"], _COLUMNS[1:]
        )

        def write() -> None:
            self._db.run(
                sql,
                (
                    name,
                    record.provider,
                    Timestamp.of(record.synced_at),
                    record.added,
                    record.removed,
                    record.unchanged,
                    record.duplicates,
                    record.over_cap,
                    record.held,
                    EdgeStateValues.encode_excluded(record.excluded),
                    record.error,
                ),
            )

            if result.held is not None:
                self._replace_held(name, result.held)

        self._db.atomically(write)

    def syncs(self) -> list[EdgeSyncRecord]:
        return [
            _record(row)
            for row in self._db.rows(
                f"SELECT {', '.join(_COLUMNS)} FROM {self._db.table('edge_syncs')} ORDER BY name"
            )
        ]

    def holders(self, cidrs: Iterable[str]) -> dict[str, list[str]]:
        holders: dict[str, list[str]] = {}

        for chunk in _chunks(list(dict.fromkeys(cidrs))):
            rows = self._db.rows(
                f"SELECT name, cidr FROM {self._db.table('edge_entries')}"
                f" WHERE cidr IN ({_marks(chunk)})",
                chunk,
            )

            for row in rows:
                holders.setdefault(str(row["cidr"]), []).append(str(row["name"]))

        return EdgeStateValues.sorted(holders)

    def entries(self, name: str, search: str = "", limit: int = 100, offset: int = 0) -> list[str]:
        matching = _matching(name, search)

        if matching is None:
            return []

        where, params = matching

        return [
            str(cidr)
            for cidr in self._db.column(
                f"SELECT cidr FROM {self._db.table('edge_entries')} WHERE {where}"
                f" ORDER BY cidr LIMIT {max(0, int(limit))} OFFSET {max(0, int(offset))}",
                params,
            )
        ]

    def count_entries(self, name: str, search: str = "") -> int:
        matching = _matching(name, search)

        if matching is None:
            return 0

        where, params = matching

        return Database.int_of(
            self._db.value(
                f"SELECT COUNT(*) FROM {self._db.table('edge_entries')} WHERE {where}", params
            )
        )

    def keep_only(self, names: Iterable[str]) -> None:
        keep = list(dict.fromkeys(names))

        def delete() -> None:
            for table in ("edge_syncs", "edge_entries"):
                self._db.run(
                    f"DELETE FROM {self._db.table(table)} WHERE name NOT IN ({_marks(keep)})"
                    if keep
                    else f"DELETE FROM {self._db.table(table)}",
                    keep,
                )

        self._db.atomically(delete)

    def _replace_held(self, name: str, held: Sequence[str]) -> None:
        table = self._db.table("edge_entries")
        stored = [
            str(cidr)
            for cidr in self._db.column(f"SELECT cidr FROM {table} WHERE name = ?", (name,))
        ]
        delete, insert = EdgeStateValues.diff(stored, held)

        for chunk in _chunks(delete):
            self._db.run(
                f"DELETE FROM {table} WHERE name = ? AND cidr IN ({_marks(chunk)})",
                [name, *chunk],
            )

        for chunk in _chunks(insert):
            self._db.run(
                f"INSERT INTO {table} (name, cidr) VALUES {', '.join('(?, ?)' for _ in chunk)}",
                [value for cidr in chunk for value in (name, cidr)],
            )


def _matching(name: str, search: str) -> tuple[str, list[str]] | None:
    """The condition and its parameters, or None when nothing matches."""
    needle = EdgeStateValues.search(search)

    if needle is None:
        return None

    if needle == "":
        return "name = ?", [name]

    return "name = ? AND cidr LIKE ?", [name, f"%{needle}%"]


def _record(row: Mapping[str, object]) -> EdgeSyncRecord:
    return EdgeSyncRecord(
        str(row["name"]),
        str(row["provider"]),
        Timestamp.at(Database.int_of(row["synced_at"])),
        Database.int_of(row["added"]),
        Database.int_of(row["removed"]),
        Database.int_of(row["unchanged"]),
        Database.int_of(row["duplicates"]),
        EdgeStateValues.decode_excluded(str(row["excluded"])),
        Database.int_of(row["over_cap"]),
        None if row["error"] is None else str(row["error"]),
        None if row["held"] is None else Database.int_of(row["held"]),
    )


def _chunks(values: list[str]) -> list[list[str]]:
    size = EdgeStateValues.CHUNK
    return [values[start : start + size] for start in range(0, len(values), size)]


def _marks(values: Sequence[str]) -> str:
    return ", ".join("?" for _ in values)
