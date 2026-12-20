"""The last sync of one edge provider, as an EdgeStateRepository keeps it."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Self, final

from shieldon.clock.timestamp import Timestamp
from shieldon.edge.edge_sync_result import EdgeSyncResult


@final
@dataclass(frozen=True, slots=True, init=False)
class EdgeSyncRecord:
    """The last sync of one edge provider, as an EdgeStateRepository keeps it.

    For an admin screen or a health check: when it ran (to the second),
    what it changed and whether it failed. The difference itself is not
    kept.

    - ``name``: the provider's name in EdgeSync ("cloudflare").
    - ``provider``: the service ("Cloudflare").
    - ``excluded``: bans left out, by EdgeExclusion value.
    - ``error``: safe to show (``EdgeLog.describe()``); None when the run
      succeeded.
    - ``held``: entries the provider holds after the run, or None when its
      list could not be read.
    """

    name: str
    provider: str
    synced_at: datetime
    added: int
    removed: int
    unchanged: int
    duplicates: int
    excluded: dict[str, int]
    over_cap: int
    error: str | None
    held: int | None

    def __init__(
        self,
        name: str,
        provider: str,
        synced_at: datetime,
        added: int = 0,
        removed: int = 0,
        unchanged: int = 0,
        duplicates: int = 0,
        excluded: Mapping[str, int] | None = None,
        over_cap: int = 0,
        error: str | None = None,
        held: int | None = None,
    ) -> None:
        fields = {
            "name": name,
            "provider": provider,
            "synced_at": Timestamp.truncate(synced_at),
            "added": added,
            "removed": removed,
            "unchanged": unchanged,
            "duplicates": duplicates,
            "excluded": dict(excluded or {}),
            "over_cap": over_cap,
            "error": error,
            "held": held,
        }
        for key, value in fields.items():
            object.__setattr__(self, key, value)

    @classmethod
    def from_result(cls, result: EdgeSyncResult, at: datetime) -> Self:
        return cls(
            result.name,
            result.provider,
            at,
            result.added,
            result.removed,
            result.unchanged,
            result.duplicates,
            result.excluded,
            result.over_cap,
            result.error,
            None if result.held is None else len(result.held),
        )

    def succeeded(self) -> bool:
        return self.error is None
