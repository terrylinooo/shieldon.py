"""An edge firewall in memory, for EdgeSync."""

from collections.abc import Callable, Sequence
from typing import final

from shieldon.edge.edge_entry import EdgeEntry
from shieldon.edge.edge_set import EdgeSet


@final
class FakeEdge:
    """An edge firewall in memory, for EdgeSync.

    Keeps its entries, counts the batches, and can fail on a given
    ``apply()`` call or on ``read()``.
    """

    def __init__(
        self,
        batch_size: int = 100,
        normalize: Callable[[EdgeEntry], EdgeEntry | None] | None = None,
    ) -> None:
        self.entries: dict[str, EdgeEntry] = {}
        self.batches: list[dict[str, list[str]]] = []
        # Ids of items held twice, as read() reports them.
        self.duplicates: list[str] = []
        self.fail_on_apply: int | None = None
        self.fail_on_read: Exception | None = None
        self._batch_size = batch_size
        self._normalize = normalize

    def seed(self, ranges: Sequence[str]) -> None:
        for notation in ranges:
            entry = EdgeEntry(notation)
            self.entries[entry.cidr] = entry

    def cidrs(self) -> list[str]:
        return list(self.entries)

    def provider(self) -> str:
        return "Fake"

    def batch_size(self) -> int:
        return self._batch_size

    def normalize(self, entry: EdgeEntry) -> EdgeEntry | None:
        return entry if self._normalize is None else self._normalize(entry)

    def read(self) -> EdgeSet:
        if self.fail_on_read is not None:
            raise self.fail_on_read

        return EdgeSet(self.entries.values(), {}, {"list": "v1"}, self.duplicates)

    def apply(
        self, current: EdgeSet, add: Sequence[EdgeEntry], remove: Sequence[EdgeEntry]
    ) -> EdgeSet:
        if self.fail_on_apply == len(self.batches) + 1:
            msg = "apply failed"
            raise RuntimeError(msg)

        batch = {"add": [e.cidr for e in add], "remove": [e.cidr for e in remove]}

        if current.duplicates():
            batch["duplicates"] = current.duplicates()
            self.duplicates = [d for d in self.duplicates if d not in current.duplicates()]

        self.batches.append(batch)

        for entry in remove:
            self.entries.pop(entry.cidr, None)

        for entry in add:
            self.entries[entry.cidr] = entry

        return current.with_changes(add, remove)
