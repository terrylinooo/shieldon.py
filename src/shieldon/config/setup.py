"""Everything a configuration builds: the stores, the firewall's pieces and the admin panel."""

import os
import sqlite3
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Self, cast, final

from shieldon.actions.prune_expired import PruneExpired
from shieldon.actions.resolve_challenge import ResolveChallenge
from shieldon.alerts.alert_channels import AlertChannels
from shieldon.alerts.alert_log import Report
from shieldon.alerts.alert_throttle import AlertThrottle
from shieldon.alerts.send_ban_alerts import SendBanAlerts
from shieldon.captcha.captcha_interface import CaptchaInterface
from shieldon.clock.system_clock import SystemClock
from shieldon.config.config_error import ConfigError
from shieldon.config.shieldon_config import ENVIRONMENT, ShieldonConfig
from shieldon.contracts.alert_writer import AlertWriter
from shieldon.contracts.app_routes import AppRoutes
from shieldon.contracts.cache import Cache
from shieldon.contracts.clock import Clock
from shieldon.contracts.component_repository import ComponentRepository
from shieldon.contracts.counter_store import CounterStore
from shieldon.contracts.edge_http import EdgeHttp
from shieldon.contracts.edge_state_repository import EdgeStateRepository
from shieldon.contracts.event_dispatcher import EventDispatcherInterface
from shieldon.contracts.hostname_resolver import HostnameResolver
from shieldon.contracts.log_repository import LogRepository
from shieldon.contracts.pipeline import Pipeline
from shieldon.contracts.rule_repository import RuleRepository
from shieldon.contracts.settings_repository import SettingsRepository
from shieldon.contracts.sql_connection import SqlConnection
from shieldon.dns.system_resolver import SystemResolver
from shieldon.edge.edge_sync_result import EdgeSyncResult
from shieldon.edge.urllib_edge_http import UrllibEdgeHttp
from shieldon.enums.database_driver import DatabaseDriver
from shieldon.enums.dialect import Dialect
from shieldon.enums.panel_locale import PanelLocale
from shieldon.enums.store_driver import StoreDriver
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.events.expired_pruned import ExpiredPruned
from shieldon.firewall import Firewall
from shieldon.http.visitor_factory import VisitorFactory, VisitorSource
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.stage import Stage
from shieldon.middleware.guard import FormOptionsFactory, Guard
from shieldon.middleware.pages import DefaultPages, PageOptions, Pages
from shieldon.panel.accounts.account_store import AccountStore
from shieldon.panel.accounts.in_memory_account_store import InMemoryAccountStore
from shieldon.panel.accounts.sql_account_store import SqlAccountStore
from shieldon.panel.asgi import AsgiPanel
from shieldon.panel.audit.in_memory_audit_log import InMemoryAuditLog
from shieldon.panel.audit.panel_audit import AuditLog
from shieldon.panel.audit.sql_audit_log import SqlAuditLog
from shieldon.panel.auth.in_memory_two_factor_policy_store import InMemoryTwoFactorPolicyStore
from shieldon.panel.auth.panel_secret_box import PanelSecretBox
from shieldon.panel.auth.password_hasher import PasswordHasher
from shieldon.panel.auth.sql_two_factor_policy_store import SqlTwoFactorPolicyStore
from shieldon.panel.auth.two_factor_policy_store import TwoFactorPolicyStore
from shieldon.panel.firewall.edge_ranges_source import EdgeRangesSource, InMemoryEdgeRanges
from shieldon.panel.firewall.edge_setup import EdgeSetup
from shieldon.panel.firewall.edge_syncs import EdgeSyncs
from shieldon.panel.firewall.edge_visitors import EdgeVisitors
from shieldon.panel.firewall.sql_edge_ranges import SqlEdgeRanges
from shieldon.panel.limits.in_memory_limit_store import InMemoryLimitStore
from shieldon.panel.limits.limit_store import LimitStore
from shieldon.panel.limits.sql_limit_store import SqlLimitStore
from shieldon.panel.logo.in_memory_logo_store import InMemoryLogoStore
from shieldon.panel.logo.logo_store import LogoStore
from shieldon.panel.logo.sql_logo_store import SqlLogoStore
from shieldon.panel.options import PanelOptions
from shieldon.panel.sessions.cache_session_store import CacheSessionStore
from shieldon.panel.sessions.in_memory_session_store import InMemorySessionStore
from shieldon.panel.sessions.session_store import SessionStore
from shieldon.panel.sessions.sql_session_store import SqlSessionStore
from shieldon.panel.storage.panel_schema import PANEL_TABLES, PanelSchema
from shieldon.panel.system.system_facts import SystemFacts
from shieldon.panel.wsgi import WsgiPanel
from shieldon.pipeline.pipeline_catalog import DEFAULT_STAGES, PipelineCatalog, StageMaker
from shieldon.pipeline.running_pipeline import RunningPipeline
from shieldon.pipeline.stage_context import StageServices
from shieldon.rules.escalation import Escalation
from shieldon.rules.requested_bans import RequestedBans
from shieldon.rules.temporary_bans import TemporaryBans
from shieldon.settings.default_settings import DEFAULT_SETTINGS
from shieldon.settings.settings import Settings
from shieldon.settings.settings_loader import SettingsLoader, layered
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.storage.cache.cache_counter_store import CacheCounterStore
from shieldon.storage.in_memory_component_repository import InMemoryComponentRepository
from shieldon.storage.in_memory_counter_store import InMemoryCounterStore
from shieldon.storage.in_memory_edge_state_repository import InMemoryEdgeStateRepository
from shieldon.storage.in_memory_log_repository import InMemoryLogRepository
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository
from shieldon.storage.in_memory_settings_repository import InMemorySettingsRepository
from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_component_repository import SqlComponentRepository
from shieldon.storage.sql.sql_counter_store import SqlCounterStore
from shieldon.storage.sql.sql_edge_state_repository import SqlEdgeStateRepository
from shieldon.storage.sql.sql_log_repository import SqlLogRepository
from shieldon.storage.sql.sql_rule_repository import SqlRuleRepository
from shieldon.storage.sql.sql_schema import SqlSchema
from shieldon.storage.sql.sql_settings_repository import SqlSettingsRepository


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class Setup:
    """Everything ``build()`` made from a configuration, for the application to mount.

    The stores (``rules``, ``logs``, ``settings``, ``edge_state``,
    ``components``, ``counters``, and the panel's ``accounts``, ``sessions``, ``limits``,
    ``two_factor_policy`` and ``audit``), the ``Database`` they share (None for the
    ``memory`` driver), the panel's options (None without
    ``panel.secret_key``), and the firewall's pieces that need the stores:
    ``firewall()``, ``guard()``, ``visitors()``, ``prune()``,
    ``sync_edge()`` and ``ban_alerts()`` read the settings the panel
    stores on each request or run (``settings_now()``), so a change
    saved there is in force without a restart. ``edge_ranges`` is where
    the edge networks' ranges are kept, ``edge_syncs`` the edge sync on
    the stored settings, ``trusted_edge``, ``events`` and ``captchas``
    what ``build()`` was given.
    Nothing is global: two setups share nothing. ``migrate()`` creates the
    tables; ``close()`` closes the SQLite file the library opened, never a
    connection of the application's.
    """

    config: ShieldonConfig
    clock: Clock
    database: Database | None
    rules: RuleRepository
    logs: LogRepository
    settings: SettingsRepository
    edge_state: EdgeStateRepository
    components: ComponentRepository
    counters: CounterStore
    accounts: AccountStore
    sessions: SessionStore
    limits: LimitStore
    two_factor_policy: TwoFactorPolicyStore
    audit: AuditLog
    pipeline: RunningPipeline
    panel: PanelOptions | None
    edge_ranges: EdgeRangesSource
    edge_syncs: EdgeSyncs
    trusted_edge: TrustedEdge | None = None
    events: EventDispatcherInterface | None = None
    captchas: Mapping[str, CaptchaInterface] = field(default_factory=dict)
    # What the middleware reads the client's address with: visitors().
    _visitors: VisitorSource = field(default_factory=VisitorFactory, repr=False)
    # The SQLite file build() opened, which close() closes: not part of the API.
    _opened: sqlite3.Connection | None = field(default=None, repr=False)
    # The edge syncs the firewall's bans start, in a thread of their own.
    _background: EdgeSyncs = field(repr=False)

    def migrate(self) -> list[str]:
        """Create the tables the stores need that do not exist yet; the tables, by name.

        Idempotent: run it on each deploy (or ``shieldon migrate``). The
        ``memory`` driver has none, and returns an empty list. Run it again
        after an upgrade to add the indexes a new version brings.
        """
        db = self.database
        if db is None:
            return []

        SqlSchema(db).create()
        PanelSchema(db).create()

        return [db.name(table) for table in Database.TABLES] + [
            db.name(table, among=PANEL_TABLES) for table in PANEL_TABLES
        ]

    def close(self) -> None:
        """Close the SQLite file ``build()`` opened; never a connection of the application's."""
        if self._opened is not None:
            self._opened.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def settings_now(self) -> Settings:
        """The settings in force now: the configuration with what the panel stored over it.

        Read again on each call (resolved once per change), so what reads
        it on a request follows the Settings page from the next request.
        """
        return self.pipeline.settings_now()

    def firewall(
        self,
        pipeline: Pipeline | None = None,
        *,
        events: EventDispatcherInterface | None = None,
    ) -> Firewall:
        """A ``Firewall`` on these stores, every setting read as the panel stores it.

        It runs ``self.pipeline``: the stages ``build()`` was given, in the
        order and with the switches the panel stored. ``pipeline`` (an
        ``InspectionPipeline`` built in code) runs instead, for advanced
        use: the panel's order and switches then do not apply to it. The
        last call made in this process counts: after one with
        ``pipeline``, the System page this process serves warns, and
        ``resolve_challenge()`` resets that pipeline's counts; a later call
        without it clears both. A panel served by another process cannot
        see it.

        On each blocked request it reads ``bans.temporary_seconds`` (how
        long a challenged visitor stays banned; None bans none, as PHP)
        and ``ipv6_prefix`` (the network a stage's requested ban counts
        by) from the settings in force. Its events go to ``events``
        (``build(events=...)`` by default), and a permanent ban it stores
        or escalates starts an edge sync in the background when
        ``edge.sync_on_change`` is on and a provider is switched on.
        """
        if pipeline is None:
            pipeline = self.pipeline

        self.pipeline.bypass(pipeline)

        return Firewall(
            pipeline,
            self._syncs_for(events, background=True),
            temporary_bans=self.temporary_bans,
            clock=self.clock,
            requested_bans=self.requested_bans,
        )

    def temporary_bans(self, seconds: int | None = None) -> TemporaryBans | None:
        """Bans of ``seconds`` for a challenged visitor; by default ``bans.temporary_seconds``.

        None when that setting is None (no temporary ban).
        """
        if seconds is None:
            seconds = self.settings_now().nullable_integer("bans.temporary_seconds", 3600)

            if seconds is None:
                return None

        return TemporaryBans(self.rules, self.clock, seconds)

    def requested_bans(self, ipv6_prefix: int | None = None) -> RequestedBans:
        """The bans a stage asks for; IPv6 counted by ``ipv6_prefix`` (the setting, 64)."""
        if ipv6_prefix is None:
            ipv6_prefix = self.settings_now().integer("ipv6_prefix", 64)

        return RequestedBans(self.rules, self.clock, self.counters, ipv6_prefix)

    def rule_list_rule(self, escalation: Escalation | None = None) -> RuleListRule:
        """The stage that applies the stored allows and bans."""
        return RuleListRule(self.rules, self.clock, escalation)

    def resolve_challenge(
        self, pipeline: Pipeline | None = None, events: EventDispatcherInterface | None = None
    ) -> ResolveChallenge:
        """What ``Guard`` checks a CAPTCHA's answer with (``Guard(resolve=...)``).

        A visitor who passes has the counts of ``pipeline`` reset: by
        default those of the pipeline the last ``firewall()`` call runs
        (``self.pipeline``, or the one built in code it was given). Give a
        ``Firewall`` built by hand's pipeline here yourself.
        """
        if pipeline is None:
            instead = self.pipeline.instead
            pipeline = self.pipeline if instead is None else instead

        return ResolveChallenge(self.rules, pipeline, self._syncs_for(events, background=True))

    def guard(
        self,
        *,
        pipeline: Pipeline | None = None,
        events: EventDispatcherInterface | None = None,
        form_options: FormOptionsFactory | None = None,
        pages: Pages | None = None,
        challenge_path: str = Guard.CHALLENGE_PATH,
    ) -> Guard:
        """The middleware's ``Guard``: ``firewall()``, the CAPTCHA and the pages in force.

        The CAPTCHA is the one of ``build(captchas=...)`` that
        ``captcha.driver`` names now (``captcha()``), so the Settings page
        switches it from the next request; without captchas a challenged
        visitor gets the blocked page. The pages are ``DefaultPages`` that
        read ``pages.show_reason`` and ``pages.contact_url`` on each page
        (``page_options()``), unless ``pages`` are given. ``pipeline`` and
        ``events`` are those of ``firewall()``; ValueError for a bad
        ``challenge_path`` (see ``Guard``).
        """
        return Guard(
            self.firewall(pipeline, events=events),
            captcha=self.captcha if self.captchas else None,
            resolve=self.resolve_challenge(pipeline, events),
            form_options=form_options,
            pages=pages if pages is not None else DefaultPages(options=self.page_options),
            challenge_path=challenge_path,
        )

    def captcha(self) -> CaptchaInterface | None:
        """The CAPTCHA ``captcha.driver`` names among ``build(captchas=...)``; None without any.

        A driver the site no longer gives (stored before it was taken
        out) falls back to the first one given.
        """
        if not self.captchas:
            return None

        driver = self.settings_now().get("captcha.driver")
        found = self.captchas.get(driver) if isinstance(driver, str) else None

        return found if found is not None else next(iter(self.captchas.values()))

    def page_options(self) -> PageOptions:
        """What the pages show, from the settings in force (``pages.*``)."""
        settings = self.settings_now()
        url = settings.get("pages.contact_url")

        return PageOptions(
            settings.boolean("pages.show_reason", False), url if isinstance(url, str) else None
        )

    def visitors(self) -> VisitorSource:
        """What the middleware reads the client's address with (``WsgiMiddleware(visitors=...)``).

        Behind ``build(trusted_edge=...)``, a function that builds the
        ``VisitorFactory.for_edge()`` of the ranges in force in
        ``edge_ranges``, again only when the Edge firewalls page changed
        them; otherwise the ``VisitorFactory`` given to ``build()``.
        """
        return self._visitors

    def ban_alerts(
        self,
        channels: AlertChannels,
        throttle: AlertThrottle | None = None,
        writer: AlertWriter | None = None,
        report: Report | None = None,
    ) -> SendBanAlerts:
        """Alerts for the bans the events in ``notifications.events`` name, read on each ban.

        Throttled by ``throttle`` when given (``SendBanAlerts.throttled()``).
        Register its ``listeners()`` with the ``EventDispatcher`` given to
        ``build(events=...)`` or ``firewall(events=...)``.
        """

        def kinds() -> list[str]:
            return self.settings_now().strings("notifications.events")

        if throttle is None:
            return SendBanAlerts.unthrottled(channels, writer, kinds, report)

        return SendBanAlerts.throttled(channels, throttle, writer, kinds, report)

    def prune_expired(self, events: EventDispatcherInterface | None = None) -> PruneExpired:
        """The clean-up of expired rules and old logs, for a scheduled job (see ``prune()``)."""
        return PruneExpired(self.rules, self.logs, self.clock, self._syncs_for(events))

    def prune(self, events: EventDispatcherInterface | None = None) -> ExpiredPruned:
        """Delete expired rules and the logs older than ``logs.retention_days`` (None keeps all).

        What ``shieldon prune`` runs, daily from a scheduled job; the
        retention is read from the settings in force, so the Settings
        page's applies from the next run. Expired permanent bans start an
        edge sync, as ``firewall()``'s do (in this call, not in the
        background).
        """
        days = self.settings_now().nullable_integer("logs.retention_days", 30)

        return self.prune_expired(events)(days)

    def sync_edge(self, dry_run: bool = False) -> tuple[bool, dict[str, EdgeSyncResult]]:
        """Push the permanent bans to the edge firewalls the settings switch on.

        What ``shieldon edge-sync`` runs from a scheduled job, and the Edge
        firewalls page's "Sync now": the providers, their credentials (the
        ones the panel sealed opened with ``panel.secret_key``),
        ``edge.dry_run``, ``edge.max_entries``, ``edge.never_block`` and
        ``edge.skip_trusted_bots`` as the panel stored them. Returns whether
        it was a dry run (``dry_run`` or ``edge.dry_run``) and each
        provider's result. ValueError when no provider is switched on.
        """
        return self.edge_syncs.run(dry_run)

    def _syncs_for(
        self, events: EventDispatcherInterface | None, *, background: bool = False
    ) -> EdgeSyncs:
        """The edge syncs, telling ``events`` (or ``build(events=...)``) of every event."""
        if events is None:
            return self._background if background else self.edge_syncs

        return self.edge_syncs.with_events(events, background=background)

    def panel_options(self) -> PanelOptions:
        """The panel's options; ConfigError without ``panel.secret_key``."""
        if self.panel is None:
            msg = (
                "panel.secret_key is required to serve the panel: 32 characters or more, "
                "kept secret (SHIELDON_PANEL_SECRET_KEY)."
            )
            raise ConfigError(msg, "panel.secret_key")

        return self.panel

    def asgi_panel(self) -> AsgiPanel:
        """The panel as an ASGI app; ConfigError without ``panel.secret_key``."""
        return AsgiPanel(self.panel_options())

    def wsgi_panel(self) -> WsgiPanel:
        """The panel as a WSGI app; ConfigError without ``panel.secret_key``."""
        return WsgiPanel(self.panel_options())


def build(
    config: ShieldonConfig,
    *,
    clock: Clock | None = None,
    visitors: VisitorFactory | None = None,
    audit: AuditLog | None = None,
    hasher: PasswordHasher | None = None,
    static_settings: Mapping[str, object] | None = None,
    routes: AppRoutes | None = None,
    stages: Sequence[str | type | Stage] = DEFAULT_STAGES,
    factories: Mapping[str, StageMaker | Stage] | None = None,
    resolver: HostnameResolver | None = None,
    schema: SettingsSchema | None = None,
    edge_ranges: EdgeRangesSource | None = None,
    trusted_edge: TrustedEdge | None = None,
    edge_proxies: Sequence[str] = (),
    trust_unix_socket: bool = False,
    captchas: Mapping[str, CaptchaInterface] | None = None,
    events: EventDispatcherInterface | None = None,
    edge_http: EdgeHttp | None = None,
) -> Setup:
    """Every store ``config`` chooses, the firewall's pieces and the panel's options.

    ``visitors`` (the middleware's ``VisitorFactory``), ``audit`` (the
    audit log, in the database by default), ``hasher`` and
    ``static_settings`` (the firewall's configuration, layered over the
    panel's ``DEFAULT_SETTINGS``) and ``routes`` (the app's own routes,
    which the probes stage lets through) go to the panel's options, with
    the firewall's stores; ``clock`` to every store.

    ``stages`` are the stages the firewall runs, in their default order
    (``DEFAULT_STAGES``, the PHP package's): the id of one of Shieldon's
    own (``"frequency"``), which Shieldon builds from the settings, an
    app's stage class, or a stage built already. ``factories`` build a
    stage by its id from the ``StageContext`` (the settings in force, the
    layout, the stores), only when it is switched on, and may replace how
    one of Shieldon's own is built. ``resolver`` makes the DNS lookups of
    the trusted crawlers and the reverse DNS rule (``SystemResolver()``).
    ``schema`` is the editable settings' (``SettingsSchema.defaults()``).
    ``edge_ranges`` is where the Edge firewalls page reads the edge
    networks' ranges and keeps its edits, and the firewall reads them:
    ``SqlEdgeRanges`` in the database (every server shares it), or
    ``InMemoryEdgeRanges`` for the ``memory`` driver. ``trusted_edge`` is
    the edge network the site is behind: ``Setup.visitors()`` then reads
    the client's address from its header, trusting its ranges in force
    (and ``edge_proxies``, your own load balancer between the two;
    ``trust_unix_socket`` as ``VisitorFactory``), and the panel says so.
    It replaces ``visitors``: ConfigError (key ``trusted_edge``) for both.
    ``captchas`` are the CAPTCHA drivers the site gives, by name
    ("image", "pow"...): ``Setup.guard()`` shows the one
    ``captcha.driver`` names, and the Settings page offers only these.
    ``events`` is told of the firewall's and the panel's events (the
    alerts' ``EventDispatcher``). ``edge_http`` is how the edge firewalls
    are reached (``UrllibEdgeHttp()``).
    The panel's Rule components page reorders and switches them, and
    turns on the components built there; ``Setup.firewall()`` runs them
    so (``Setup.pipeline``). Raises ConfigError (key ``stages``) when a
    stage or a factory does not fit.
    Opens the SQLite file (made, readable by its owner only, when
    missing), or calls ``database.connection`` once when it is a
    function: the setup keeps that one connection, never reconnects and
    never closes it (reconnecting and pooling are the application's).
    Raises ConfigError for a file it cannot open, a function that returns
    no connection, or a connection of another driver than
    ``database.driver``. The tables are
    not created: call ``migrate()``.
    """
    clock = clock if clock is not None else SystemClock()
    opened, db = _database(config)

    counters = _counters(config, db, clock)
    sessions = _sessions(config, db)

    accounts: AccountStore = InMemoryAccountStore() if db is None else SqlAccountStore(db)
    limits: LimitStore = InMemoryLimitStore() if db is None else SqlLimitStore(db)
    policy: TwoFactorPolicyStore = (
        InMemoryTwoFactorPolicyStore() if db is None else SqlTwoFactorPolicyStore(db)
    )

    logo: LogoStore = InMemoryLogoStore() if db is None else SqlLogoStore(db)

    if audit is None:
        audit = InMemoryAuditLog() if db is None else SqlAuditLog(db)

    if db is None:
        rules: RuleRepository = InMemoryRuleRepository(clock)
        logs: LogRepository = InMemoryLogRepository()
        settings: SettingsRepository = InMemorySettingsRepository()
        edge_state: EdgeStateRepository = InMemoryEdgeStateRepository()
        components: ComponentRepository = InMemoryComponentRepository()
    else:
        rules = SqlRuleRepository(db, clock)
        logs = SqlLogRepository(db)
        settings = SqlSettingsRepository(db)
        edge_state = SqlEdgeStateRepository(db)
        components = SqlComponentRepository(db, clock)

    loader = SettingsLoader(
        layered(DEFAULT_SETTINGS, static_settings if static_settings is not None else {}),
        settings,
        schema,
    )

    try:
        catalog = PipelineCatalog(stages, components, factories)
    except (TypeError, ValueError) as error:
        raise ConfigError(f"stages: {error}", "stages") from error

    pipeline = RunningPipeline(
        catalog,
        loader,
        StageServices(
            rules=rules,
            counters=counters,
            clock=clock,
            resolver=resolver if resolver is not None else SystemResolver(),
            routes=routes,
        ),
    )
    panel = config.panel

    if edge_ranges is None:
        edge_ranges = InMemoryEdgeRanges() if db is None else SqlEdgeRanges(db, clock)

    source = _visitors(edge_ranges, trusted_edge, edge_proxies, trust_unix_socket, visitors)
    captchas = dict(captchas or {})
    http = edge_http if edge_http is not None else UrllibEdgeHttp()
    box = None if panel.secret_key is None else PanelSecretBox(panel.secret_key)
    syncs = EdgeSyncs(pipeline, EdgeSetup(http, box), rules, edge_state, clock, events=events)
    options = (
        None
        if panel.secret_key is None
        else PanelOptions(
            secret_key=panel.secret_key,
            accounts=accounts,
            sessions=sessions,
            limits=limits,
            two_factor_policy=policy,
            audit=audit,
            rules=rules,
            logs=logs,
            settings=settings,
            edge_state=edge_state,
            components=components,
            routes=routes,
            static_settings=static_settings if static_settings is not None else {},
            schema=schema,
            pipeline=pipeline,
            path=panel.path,
            session_minutes=panel.session_minutes,
            secure_cookie=panel.secure_cookie,
            cookie_name=panel.cookie_name,
            visitors=source,
            trusted_edge=trusted_edge,
            captcha_drivers=tuple(captchas),
            events=events,
            edge_http=http,
            secret_box=box,
            app_name=panel.app_name,
            locale=PanelLocale(panel.locale),
            logo=logo,
            logo_url=panel.logo_url,
            edge_ranges=edge_ranges,
            clock=clock,
            hasher=hasher if hasher is not None else PasswordHasher(),
            system=_facts(config),
        )
    )

    return Setup(
        config=config,
        clock=clock,
        database=db,
        rules=rules,
        logs=logs,
        settings=settings,
        edge_state=edge_state,
        components=components,
        counters=counters,
        accounts=accounts,
        sessions=sessions,
        limits=limits,
        two_factor_policy=policy,
        audit=audit,
        pipeline=pipeline,
        panel=options,
        edge_ranges=edge_ranges,
        edge_syncs=syncs,
        trusted_edge=trusted_edge,
        events=events,
        captchas=captchas,
        _visitors=source,
        _opened=opened,
        _background=syncs.with_events(events, background=True),
    )


def _visitors(
    ranges: EdgeRangesSource,
    edge: TrustedEdge | None,
    proxies: Sequence[str],
    unix: bool,
    given: VisitorFactory | None,
) -> VisitorSource:
    """What the firewall and the panel read the client's address with."""
    if edge is None:
        return given if given is not None else VisitorFactory(trust_unix_socket=unix)

    if given is not None:
        msg = (
            "trusted_edge: give the edge or a VisitorFactory of your own (visitors), "
            "not both: the edge's factory is built from the ranges the panel edits."
        )
        raise ConfigError(msg, "trusted_edge")

    try:
        return EdgeVisitors(ranges, edge, proxies, trust_unix_socket=unix)
    except ValueError as error:
        raise ConfigError(f"edge_proxies: {error}", "edge_proxies") from error


def _facts(config: ShieldonConfig) -> SystemFacts:
    """What the System page says of the configuration: its drivers and its variables."""
    database = config.database.kind
    values: dict[str, object] = {
        "database.driver": database.value,
        "database.path": config.database.path,
        "database.prefix": config.database.prefix,
        "counters.driver": config.counters.kind.value,
        "panel.sessions.driver": config.panel.sessions.kind.value,
        "panel.path": config.panel.path,
        "panel.secret_key": config.panel.secret_key,
        "panel.session_minutes": config.panel.session_minutes,
    }

    return SystemFacts(
        database=database.value,
        prefix=None if database is DatabaseDriver.MEMORY else config.database.prefix,
        counters=_in_force(config.counters.kind, database),
        sessions=_in_force(config.panel.sessions.kind, database),
        variables={key: (name, values.get(key)) for key, name in ENVIRONMENT.items()},
    )


def _in_force(driver: StoreDriver, database: DatabaseDriver) -> str:
    """Where a store really is: ``database`` on the ``memory`` database is in the process."""
    memory = driver is StoreDriver.DATABASE and database is DatabaseDriver.MEMORY

    return StoreDriver.MEMORY.value if memory else driver.value


def _database(config: ShieldonConfig) -> tuple[sqlite3.Connection | None, Database | None]:
    """The connection the library opened (None when it is the application's), and the Database."""
    database = config.database
    driver = database.kind

    if driver is DatabaseDriver.MEMORY:
        return None, None

    if database.path is not None:
        opened = _open_sqlite(database.path)

        return opened, Database(opened, database.prefix, Dialect.SQLITE)

    connection = _connection(database.connection)
    dialect = Dialect(driver.value)

    try:
        actual: Dialect | None = Dialect.of(connection)
    except ValueError:
        actual = None  # A driver Dialect does not know: database.driver says which.

    if actual is not None and actual is not dialect:
        msg = f"database.connection is a {actual} connection, but database.driver is {driver}."
        raise ConfigError(msg, "database.connection")

    try:
        return None, Database(connection, database.prefix, dialect)
    except ValueError as error:
        raise ConfigError(f"database.connection: {error}", "database.connection") from error


def _connection(source: object) -> SqlConnection:
    if not callable(source) or hasattr(source, "cursor"):
        return source  # type: ignore[return-value]

    connection = source()
    if not hasattr(connection, "cursor"):
        msg = (
            "database.connection: the function returned "
            f"{type(connection).__name__}, not a DB-API 2.0 connection."
        )
        raise ConfigError(msg, "database.connection")

    return connection  # type: ignore[no-any-return]


def _open_sqlite(path: str) -> sqlite3.Connection:
    """The SQLite file at ``path``, made readable by its owner only when missing."""
    if path != ":memory:" and not os.path.exists(path):
        # The file holds password hashes and sessions: readable by its owner only.
        try:
            os.close(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
        except OSError as error:
            msg = f"database.path: Cannot create {path}: {error.strerror}"
            raise ConfigError(msg, "database.path") from error

    try:
        # One connection the threads of a worker share; Database serializes the statements.
        return sqlite3.connect(path, check_same_thread=False)
    except sqlite3.Error as error:
        msg = f"database.path: Cannot open {path}: {error}"
        raise ConfigError(msg, "database.path") from error


def _counters(config: ShieldonConfig, db: Database | None, clock: Clock) -> CounterStore:
    driver = config.counters.kind

    if driver is StoreDriver.CACHE:
        return CacheCounterStore(cast(Cache, config.counters.cache), clock)

    if driver is StoreDriver.DATABASE and db is not None:
        return SqlCounterStore(db, clock)

    return InMemoryCounterStore(clock)


def _sessions(config: ShieldonConfig, db: Database | None) -> SessionStore:
    driver = config.panel.sessions.kind

    if driver is StoreDriver.CACHE:
        return CacheSessionStore(cast(Cache, config.panel.sessions.cache))

    if driver is StoreDriver.DATABASE and db is not None:
        return SqlSessionStore(db)

    return InMemorySessionStore()
