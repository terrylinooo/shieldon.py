"""The edge sync on the stored settings: on demand, and after a change that may move the bans."""

import logging
import threading
from collections.abc import Callable
from typing import Final, Self, TypeVar, final

from shieldon.actions.sync_edge import SyncEdge
from shieldon.contracts.clock import Clock
from shieldon.contracts.edge_state_repository import EdgeStateRepository
from shieldon.contracts.event_dispatcher import EventDispatcherInterface
from shieldon.contracts.rule_repository import RuleRepository
from shieldon.edge.desired_blocklist import DesiredBlocklist
from shieldon.edge.edge_sync import EdgeSync
from shieldon.edge.edge_sync_result import EdgeSyncResult
from shieldon.enums.rule_type import RuleType
from shieldon.events.ban_escalated import BanEscalated
from shieldon.events.expired_pruned import ExpiredPruned
from shieldon.events.ip_allowed import IpAllowed
from shieldon.events.ip_banned import IpBanned
from shieldon.events.ip_unbanned import IpUnbanned
from shieldon.events.settings_updated import SettingsUpdated
from shieldon.inspection.rules.trusted_bot_rule import TrustedBotRule
from shieldon.panel.firewall.edge_setup import DRIVERS, EdgeSetup
from shieldon.panel.firewall.panel_firewall import PanelFirewall
from shieldon.pipeline.builtin_stages import BuiltinStages
from shieldon.pipeline.running_pipeline import RunningPipeline
from shieldon.settings.settings import Settings

E = TypeVar("E")
LOGGER: Final = logging.getLogger("shieldon.panel")
# The setting whose change can take a ban off the edge.
_ALLOW_LIST: Final = "rules.ip.allow"


@final
class EdgeSyncs:
    """Runs Core's SyncEdge on the stored settings (PHP: EdgeRunner, Listeners\\QueueEdgeSync).

    The edge as the settings in force set it up (``edge.drivers``, each
    provider's settings and the credentials the panel sealed,
    ``edge.dry_run``, ``edge.max_entries``, ``edge.never_block``, and the
    crawlers the trusted crawlers' stage verifies kept off when
    ``edge.skip_trusted_bots`` is on, as PHP's EdgeSetup does): the
    same for the Edge firewalls page's "Sync now", ``Setup.sync_edge()``
    (the scheduled ``shieldon edge-sync``) and the syncs after a change.

    As an event dispatcher, given to the panel's actions and to the
    firewall (``Setup.firewall()``), it runs one after a change that may
    move what the edge should block, when ``edge.sync_on_change`` is on
    (the default) and a provider is switched on: a permanent ban stored,
    escalated or lifted, an address allowed, the allow list or an edge
    setting changed, expired rules deleted. PHP queues a job for it; this
    port has no queue. The panel's runs in the request, as PHP's "sync"
    queue connection does; with ``background`` (the firewall's) it runs in
    a thread of its own, one at a time, so a visitor's request never waits
    for the providers, and the bans that come before it starts go in the
    same run. It never raises into the change: a failure goes to the
    ``shieldon.panel`` logger (its class only), and the next sync catches
    up. ``events``, the site's own dispatcher (its alerts, say), is told
    of every event after it.
    """

    __slots__ = (
        "_background",
        "_clock",
        "_edge",
        "_events",
        "_lock",
        "_pending",
        "_pipeline",
        "_rules",
        "_state",
        "_thread",
    )

    def __init__(
        self,
        pipeline: RunningPipeline,
        edge: EdgeSetup,
        rules: RuleRepository,
        state: EdgeStateRepository,
        clock: Clock,
        *,
        background: bool = False,
        events: EventDispatcherInterface | None = None,
    ) -> None:
        self._events = events
        self._pipeline = pipeline
        self._edge = edge
        self._rules = rules
        self._state = state
        self._clock = clock
        self._background = background
        self._lock = threading.Lock()
        self._pending = False
        self._thread: threading.Thread | None = None

    @classmethod
    def of(
        cls, firewall: PanelFirewall, clock: Clock, events: EventDispatcherInterface | None = None
    ) -> Self:
        """The panel's: on the stores and the edge setup of its firewall, run in the request."""
        return cls(
            firewall.pipeline,
            firewall.edge,
            firewall.rules,
            firewall.edge_state,
            clock,
            events=events,
        )

    def with_events(
        self, events: EventDispatcherInterface | None, *, background: bool = False
    ) -> Self:
        """The same syncs telling ``events``; in a thread of their own with ``background``."""
        return type(self)(
            self._pipeline,
            self._edge,
            self._rules,
            self._state,
            self._clock,
            background=background,
            events=events,
        )

    def enabled(self, settings: Settings | None = None) -> bool:
        """Whether a provider is switched on (``edge.drivers``)."""
        return bool(
            self._edge.drivers(self._pipeline.settings.load() if settings is None else settings)
        )

    def run(self, dry_run: bool = False) -> tuple[bool, dict[str, EdgeSyncResult]]:
        """Push the bans to every provider switched on: the dry run, and each result.

        A dry run when ``dry_run`` or ``edge.dry_run`` says so. ValueError
        when no provider is switched on; any failure of the settings or
        the state store as it is.
        """
        settings = self._pipeline.settings.load()

        if not self.enabled(settings):
            msg = "No edge firewall is switched on."
            raise ValueError(msg)

        dry_run = dry_run or settings.boolean("edge.dry_run", False)
        built, failed = self._edge.providers(settings)
        desired = DesiredBlocklist(
            self._rules,
            self._edge.safety(settings, self._trusted_bots(settings)),
            settings.integer("edge.max_entries", 1000),
        )
        results = SyncEdge(
            EdgeSync(desired, built),
            self._state,
            self._clock,
            unbuilt=failed,
            services={name: DRIVERS.get(name, name) for name in failed},
        )(dry_run)

        return dry_run, results

    def _trusted_bots(self, settings: Settings) -> Callable[[str], bool] | None:
        """What verifies a crawler, when ``edge.skip_trusted_bots`` and its stage are on."""
        if not settings.boolean("edge.skip_trusted_bots", True):
            return None

        layout = self._pipeline.layout(settings)
        entry = layout.find(BuiltinStages.TRUSTED_BOTS)

        if entry is None or not entry.enabled:
            return None

        stage = self._pipeline.build(entry, settings, layout)

        return stage.is_verified if isinstance(stage, TrustedBotRule) else None

    def dispatch(self, event: E) -> E:
        """Run a sync after ``event`` when it may change what the edge holds (see above)."""
        if _relevant(event):
            try:
                settings = self._pipeline.settings.load()

                if settings.boolean("edge.sync_on_change", True) and self.enabled(settings):
                    self._queue()
            except Exception as error:  # reported, as PHP's listener reports it
                _failed(error)

        if self._events is not None:
            self._events.dispatch(event)

        return event

    def wait(self, timeout: float | None = None) -> None:
        """Wait for the sync running in the background, if any (tests, a worker shutting down)."""
        thread = self._thread

        if thread is not None:
            thread.join(timeout)

    def _queue(self) -> None:
        if not self._background:
            self.run()
            return

        with self._lock:
            # One waits to start at a time: it pushes every ban made until then.
            if self._pending:
                return

            self._pending = True

        thread = threading.Thread(target=self._sync, name="shieldon-edge-sync", daemon=True)
        self._thread = thread
        thread.start()

    def _sync(self) -> None:
        with self._lock:
            self._pending = False

        try:
            self.run()
        except Exception as error:
            _failed(error)


def _failed(error: Exception) -> None:
    LOGGER.error("Shieldon could not sync the edge after a change: %s", type(error).__name__)


def _relevant(event: object) -> bool:
    if isinstance(event, IpBanned):
        return DesiredBlocklist.pushes(event.rule)

    if isinstance(event, IpUnbanned):
        return event.rule.type is RuleType.DENY

    if isinstance(event, ExpiredPruned):
        return event.rules > 0

    if isinstance(event, SettingsUpdated):
        return any(
            key == _ALLOW_LIST or key.startswith("edge.")
            for key in (*event.stored, *event.forgotten)
        )

    return isinstance(event, IpAllowed | BanEscalated)
