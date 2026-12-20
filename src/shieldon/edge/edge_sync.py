"""Makes each edge firewall's list hold the site's permanent bans, and nothing else."""

import re
from collections.abc import Mapping, Sequence
from typing import Final, final

from shieldon.contracts.edge_blocklist import EdgeBlocklist
from shieldon.edge.desired_blocklist import DesiredBlocklist
from shieldon.edge.desired_set import DesiredSet
from shieldon.edge.edge_entry import EdgeEntry
from shieldon.edge.edge_log import EdgeLog
from shieldon.edge.edge_set import EdgeSet
from shieldon.edge.edge_sync_result import EdgeSyncResult
from shieldon.edge.invalid_edge_setting import InvalidEdgeSetting

# A string PHP turns into an integer array key: a decimal integer written
# without a sign "+", leading zeros or "-0", within PHP_INT_MIN..PHP_INT_MAX.
_INTEGER_KEY: Final = re.compile(r"0|-?[1-9][0-9]*")
_INT_MIN: Final = -(2**63)
_INT_MAX: Final = 2**63 - 1


@final
class EdgeSync:
    """Makes each edge firewall's list hold the site's permanent bans, and nothing else.

    Reconciliation, not a stream of changes. Each run works out what a
    provider should hold (DesiredBlocklist), reads what it holds, and
    applies the difference in batches, removals first so a full list has
    room (duplicate items the provider holds for one entry, then entries
    that should not be there). Whatever went wrong last time (a failed
    batch, an outage, a ban lifted or expired meanwhile, an entry added or
    deleted by hand at the provider) is therefore put right by the next
    run. Run it from a scheduled job, and after bans if you want them at the
    edge sooner; one run at a time per list.

    It never raises: every failure is in its provider's result, and stops
    that provider for this run only. It is not meant for the request path,
    which an edge outage then never reaches.
    """

    __slots__ = ("_desired", "_edges")

    def __init__(self, desired: DesiredBlocklist, edges: Mapping[str, EdgeBlocklist]) -> None:
        """``edges`` keyed by a name of your choice, such as "cloudflare".

        ``EdgeProviders.from_settings()`` gives them. Raises
        InvalidEdgeSetting when a name is empty or a number (one PHP would
        key as an integer, so one configuration works on both).
        """
        for name in edges:
            if not isinstance(name, str) or name == "" or _is_integer_key(name):
                msg = "An edge provider's name must not be empty or a number."
                raise InvalidEdgeSetting(msg)

        self._desired = desired
        self._edges = dict(edges)

    def names(self) -> list[str]:
        return list(self._edges)

    def run(self, dry_run: bool = False) -> dict[str, EdgeSyncResult]:
        """Sync every provider, keyed by its name.

        With ``dry_run``, only work out and report the difference, changing
        nothing.
        """
        return {name: self._sync(name, edge, dry_run) for name, edge in self._edges.items()}

    def _sync(self, name: str, edge: EdgeBlocklist, dry_run: bool) -> EdgeSyncResult:
        provider = "unknown"

        try:
            provider = edge.provider()
            desired = self._desired.for_edge(edge)
            current = edge.read()
        except Exception as e:
            return EdgeSyncResult(name, provider, dry_run, error=EdgeLog.describe(e))

        wanted = EdgeSet(desired.entries)
        to_add = [entry for entry in desired.entries if not current.has(entry)]
        to_remove = [entry for entry in current.entries() if not wanted.has(entry)]
        duplicates = current.duplicates()
        found = _Found(name, provider, dry_run, to_add, to_remove, current, desired, duplicates)

        if dry_run:
            return found.result(0, 0, current)

        added = 0
        removed = 0

        try:
            batch = max(1, edge.batch_size())

            for chunk in _chunks(duplicates, batch):
                current = edge.apply(current.with_duplicates(chunk), [], [])
                removed += len(chunk)

            for entries in _chunks(to_remove, batch):
                current = edge.apply(current, [], entries)
                removed += len(entries)

            for entries in _chunks(to_add, batch):
                current = edge.apply(current, entries, [])
                added += len(entries)
        except Exception as e:
            return found.result(added, removed, current, EdgeLog.describe(e))

        return found.result(added, removed, current)


@final
class _Found:
    """The difference a sync found, to build its result from."""

    __slots__ = (
        "desired",
        "dry_run",
        "duplicates",
        "name",
        "provider",
        "to_add",
        "to_remove",
        "unchanged",
    )

    def __init__(
        self,
        name: str,
        provider: str,
        dry_run: bool,
        to_add: list[EdgeEntry],
        to_remove: list[EdgeEntry],
        current: EdgeSet,
        desired: DesiredSet,
        duplicates: list[str],
    ) -> None:
        self.name = name
        self.provider = provider
        self.dry_run = dry_run
        self.to_add = to_add
        self.to_remove = to_remove
        self.unchanged = current.count() - len(to_remove)
        self.desired = desired
        self.duplicates = duplicates

    def result(
        self, added: int, removed: int, held: EdgeSet, error: str | None = None
    ) -> EdgeSyncResult:
        return EdgeSyncResult(
            self.name,
            self.provider,
            self.dry_run,
            self.to_add,
            self.to_remove,
            added,
            removed,
            self.unchanged,
            self.desired.excluded,
            self.desired.over_cap,
            len(self.duplicates),
            error,
            [entry.cidr for entry in held.entries()],
        )


def _chunks[T](items: Sequence[T], size: int) -> list[list[T]]:
    """PHP's array_chunk()."""
    return [list(items[i : i + size]) for i in range(0, len(items), size)]


def _is_integer_key(name: str) -> bool:
    return _INTEGER_KEY.fullmatch(name) is not None and _INT_MIN <= int(name) <= _INT_MAX
