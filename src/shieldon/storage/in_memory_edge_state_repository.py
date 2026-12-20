"""An EdgeStateRepository that lives in the current process."""

import threading
from collections.abc import Iterable
from datetime import datetime
from typing import final

from shieldon.edge.edge_sync_record import EdgeSyncRecord
from shieldon.edge.edge_sync_result import EdgeSyncResult
from shieldon.storage.edge_state_values import EdgeStateValues


@final
class InMemoryEdgeStateRepository:
    """An ``EdgeStateRepository`` that lives in the current process.

    Meant for tests and for a sync whose state nothing else reads. Every
    method holds a lock, so the threads of one process can share it.
    """

    def __init__(self) -> None:
        self._syncs: dict[str, EdgeSyncRecord] = {}
        # CIDRs held, by provider name.
        self._held: dict[str, set[str]] = {}
        self._lock = threading.Lock()

    def record(self, result: EdgeSyncResult, at: datetime) -> None:
        name = EdgeStateValues.check_name(result.name)

        if result.dry_run:
            return

        record = EdgeSyncRecord.from_result(result, at)
        # Read back as a store would: the exclusions sorted by key.
        excluded = EdgeStateValues.decode_excluded(EdgeStateValues.encode_excluded(record.excluded))

        with self._lock:
            self._syncs[name] = EdgeSyncRecord(
                record.name,
                record.provider,
                record.synced_at,
                record.added,
                record.removed,
                record.unchanged,
                record.duplicates,
                excluded,
                record.over_cap,
                record.error,
                record.held,
            )

            if result.held is not None:
                self._held[name] = set(result.held)

    def syncs(self) -> list[EdgeSyncRecord]:
        with self._lock:
            return [self._syncs[name] for name in sorted(self._syncs)]

    def holders(self, cidrs: Iterable[str]) -> dict[str, list[str]]:
        holders: dict[str, list[str]] = {}

        with self._lock:
            for cidr in dict.fromkeys(cidrs):
                for name, held in self._held.items():
                    if cidr in held:
                        holders.setdefault(cidr, []).append(name)

        return EdgeStateValues.sorted(holders)

    def entries(self, name: str, search: str = "", limit: int = 100, offset: int = 0) -> list[str]:
        start = max(0, offset)

        return self._matching(name, search)[start : start + max(0, limit)]

    def count_entries(self, name: str, search: str = "") -> int:
        return len(self._matching(name, search))

    def keep_only(self, names: Iterable[str]) -> None:
        keep = set(names)

        with self._lock:
            self._syncs = {name: sync for name, sync in self._syncs.items() if name in keep}
            self._held = {name: held for name, held in self._held.items() if name in keep}

    def _matching(self, name: str, search: str) -> list[str]:
        needle = EdgeStateValues.search(search)

        if needle is None:
            return []

        with self._lock:
            held = list(self._held.get(name, ()))

        return sorted(cidr for cidr in held if needle in cidr)
