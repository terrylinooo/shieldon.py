"""What a stage is built with: the settings in force, the layout, the firewall's stores."""

from dataclasses import dataclass
from typing import final

from shieldon.contracts.app_routes import AppRoutes
from shieldon.contracts.clock import Clock
from shieldon.contracts.counter_store import CounterStore
from shieldon.contracts.hostname_resolver import HostnameResolver
from shieldon.contracts.rule_repository import RuleRepository
from shieldon.pipeline.pipeline_layout import PipelineLayout
from shieldon.settings.settings import Settings


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class StageServices:
    """The firewall's stores and services the stages are built on, which never change.

    - ``rules``: the stored allows and bans (``RuleListRule``).
    - ``counters``: the filters' and the trusted crawlers' counters.
    - ``clock``: the time every stage reads.
    - ``resolver``: the DNS lookups of the trusted crawlers and the reverse
      DNS rule (``SystemResolver`` unless the app gives one).
    - ``routes``: the app's own routes, which the probes stage lets through.
    """

    rules: RuleRepository
    counters: CounterStore
    clock: Clock
    resolver: HostnameResolver
    routes: AppRoutes | None = None

    def context(self, settings: Settings, layout: PipelineLayout) -> "StageContext":
        """What a stage of ``layout`` is built with under ``settings``."""
        return StageContext(
            settings=settings,
            layout=layout,
            rules=self.rules,
            counters=self.counters,
            clock=self.clock,
            resolver=self.resolver,
            routes=self.routes,
        )


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class StageContext:
    """What a stage is built with: what an app's stage factory is called with.

    The settings in force (the configuration with what the panel stored
    over it), the layout the stage runs in, and the firewall's stores and
    services (``StageServices``). A factory reads its options from
    ``settings``, so a change saved in the panel reaches the stage when the
    pipeline is next rebuilt.
    """

    settings: Settings
    layout: PipelineLayout
    rules: RuleRepository
    counters: CounterStore
    clock: Clock
    resolver: HostnameResolver
    routes: AppRoutes | None = None
