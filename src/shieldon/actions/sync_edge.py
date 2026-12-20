"""Push the permanent bans to the edge firewalls and keep what each run did."""

from collections.abc import Mapping
from typing import final

from shieldon.contracts.clock import Clock
from shieldon.contracts.edge_state_repository import EdgeStateRepository
from shieldon.contracts.event_dispatcher import EventDispatcherInterface
from shieldon.edge.edge_sync import EdgeSync
from shieldon.edge.edge_sync_result import EdgeSyncResult
from shieldon.events.edge_synced import EdgeSynced


@final
class SyncEdge:
    """Push the permanent bans to the edge firewalls and keep what each run did.

    The bans go out through EdgeSync, and each run is kept in an
    EdgeStateRepository, for the admin panel and health checks. A dry run
    changes nothing and records nothing.

    It never raises for a provider: a provider that failed, or whose
    settings could not be built (``unbuilt``), has a result with its error.
    Only a failure of the state store itself is raised, after every provider
    has run.
    """

    __slots__ = ("_clock", "_events", "_services", "_state", "_sync", "_unbuilt")

    def __init__(
        self,
        sync: EdgeSync,
        state: EdgeStateRepository,
        clock: Clock,
        events: EventDispatcherInterface | None = None,
        unbuilt: Mapping[str, str] | None = None,
        services: Mapping[str, str] | None = None,
    ) -> None:
        """``unbuilt``: providers whose settings could not be built.

        A safe message (``EdgeLog.describe()``) keyed by name. ``services``:
        the service of an unbuilt provider ("Cloudflare") keyed by name; the
        name stands in for it otherwise.
        """
        self._sync = sync
        self._state = state
        self._clock = clock
        self._events = events
        self._unbuilt = dict(unbuilt or {})
        self._services = dict(services or {})

    def __call__(self, dry_run: bool = False) -> dict[str, EdgeSyncResult]:
        """The results keyed by the provider's name, the unbuilt ones first."""
        results = {
            name: EdgeSyncResult(name, self._services.get(name, name), dry_run, error=error)
            for name, error in self._unbuilt.items()
        }

        # PHP's $results += ...: a provider both unbuilt and built keeps the first.
        for name, result in self._sync.run(dry_run).items():
            results.setdefault(name, result)

        if not dry_run:
            now = self._clock.now()

            for result in results.values():
                self._state.record(result, now)

            self._state.keep_only(list(results))

        if self._events is not None:
            self._events.dispatch(EdgeSynced(results, dry_run))

        return results
