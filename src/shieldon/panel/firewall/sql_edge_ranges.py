"""The edge networks' ranges in the panel's files table, which every server shares."""

import json
import threading
from collections.abc import Sequence
from typing import Final, final

from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.clock import Clock
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.edge_ranges import EdgeRanges
from shieldon.http.proxy_ranges import ProxyRanges
from shieldon.panel.storage.panel_schema import PANEL_TABLES
from shieldon.storage.sql.database import Database

# A copy's row in the panel's files table, by edge (PHP: EdgeRangesStore::PREFIX).
PREFIX: Final = "edge-ranges."


@final
class SqlEdgeRanges:
    """The edge ranges in the panel's files table, which every server shares (PHP: EdgeRangesStore).

    One row per edge (``edge-ranges.cloudflare``...), the copy the panel
    refreshed or edited as JSON; the ranges Shieldon ships when there is
    none. A request does not read the table each time: what was read is
    kept for ``MEMORY_SECONDS``, and an edit made through this object is in
    force at once, so another server picks it up within a minute, as PHP's
    store. Reading never raises: a row that cannot be read or used falls
    back to the shipped ranges, with the problem.
    """

    MEMORY_SECONDS: Final = 60

    __slots__ = ("_clock", "_db", "_lock", "_memory")

    def __init__(self, db: Database, clock: Clock) -> None:
        self._db = db
        self._clock = clock
        self._lock = threading.Lock()
        self._memory: dict[TrustedEdge, tuple[ProxyRanges, int]] = {}

    def ranges(self, edge: TrustedEdge) -> ProxyRanges:
        now = Timestamp.of(self._clock.now())
        kept = self._memory.get(edge)

        if kept is not None and now < kept[1]:
            return kept[0]

        ranges = self._load(edge)
        self._memory[edge] = (ranges, now + self.MEMORY_SECONDS)

        return ranges

    def put(
        self,
        edge: TrustedEdge,
        ranges: Sequence[str],
        updated: str,
        source: str,
        edited: str | None = None,
    ) -> ProxyRanges:
        data = EdgeRanges.to_dict(edge, ranges, updated, source, edited)
        upsert = self._db.dialect.upsert(
            self._table(),
            ["name", "type", "content", "updated_at"],
            ["name"],
            ["type", "content", "updated_at"],
        )
        content = json.dumps(data, separators=(",", ":"))

        try:
            self._db.run(
                upsert,
                (PREFIX + edge.value, "application/json", content, Timestamp.of(self._clock.now())),
            )
        except Exception as error:
            raise _unstored("stored", error) from error

        with self._lock:
            self._memory.pop(edge, None)

        return EdgeRanges.from_dict(edge, data)

    def forget(self, edge: TrustedEdge) -> ProxyRanges:
        try:
            self._db.run(f"DELETE FROM {self._table()} WHERE name = ?", (PREFIX + edge.value,))
        except Exception as error:
            raise _unstored("deleted", error) from error

        with self._lock:
            self._memory.pop(edge, None)

        return EdgeRanges.shipped(edge)

    def _load(self, edge: TrustedEdge) -> ProxyRanges:
        try:
            content = self._db.value(
                f"SELECT content FROM {self._table()} WHERE name = ?", (PREFIX + edge.value,)
            )
        except Exception as error:
            return EdgeRanges.shipped(
                edge,
                "the refreshed ranges in the panel_files table cannot be read "
                f"({type(error).__name__}); the ranges Shieldon ships are used instead",
            )

        if content is None:
            return EdgeRanges.shipped(edge)

        try:
            return EdgeRanges.from_dict(edge, json.loads(str(content)))
        except ValueError as error:  # json.JSONDecodeError is a ValueError
            return EdgeRanges.shipped(
                edge,
                f"the refreshed ranges in the panel_files table could not be used ({error}); "
                "the ranges Shieldon ships are used instead",
            )

    def _table(self) -> str:
        return self._db.table("panel_files", PANEL_TABLES)


def _unstored(what: str, error: Exception) -> RuntimeError:
    return RuntimeError(
        f"The ranges could not be {what} in the panel_files table "
        f'({type(error).__name__}): run "shieldon migrate" if it is missing.'
    )
