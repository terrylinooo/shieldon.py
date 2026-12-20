"""Dispatched after the bans were pushed to the edge firewalls (SyncEdge)."""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import final

from shieldon.edge.edge_sync_result import EdgeSyncResult


@final
@dataclass(frozen=True, slots=True)
class EdgeSynced:
    """Dispatched after the bans were pushed to the edge firewalls (SyncEdge).

    Or after a dry run worked out what would be pushed.

    - ``results``: keyed by the provider's name (a read-only mapping).
    - ``dry_run``: whether nothing was changed.
    """

    results: Mapping[str, EdgeSyncResult]
    dry_run: bool

    # Compared by value but not hashable: its results are a mapping.
    __hash__ = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        object.__setattr__(self, "results", MappingProxyType(dict(self.results)))

    def succeeded(self) -> bool:
        return all(result.succeeded() for result in self.results.values())
