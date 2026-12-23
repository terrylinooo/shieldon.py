"""How the admin panel is set up."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import ClassVar, Final, final

from shieldon.clock.system_clock import SystemClock
from shieldon.contracts.app_routes import AppRoutes
from shieldon.contracts.clock import Clock
from shieldon.contracts.component_repository import ComponentRepository
from shieldon.contracts.edge_http import EdgeHttp
from shieldon.contracts.edge_state_repository import EdgeStateRepository
from shieldon.contracts.event_dispatcher import EventDispatcherInterface
from shieldon.contracts.log_repository import LogRepository
from shieldon.contracts.rule_repository import RuleRepository
from shieldon.contracts.secret_box import SecretBox
from shieldon.contracts.settings_repository import SettingsRepository
from shieldon.enums.panel_locale import PanelLocale
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory, VisitorSource
from shieldon.inspection.stage import Stage
from shieldon.panel.accounts.account_store import AccountStore
from shieldon.panel.audit.in_memory_audit_log import InMemoryAuditLog
from shieldon.panel.audit.panel_audit import AuditLog
from shieldon.panel.auth.in_memory_two_factor_policy_store import InMemoryTwoFactorPolicyStore
from shieldon.panel.auth.password_hasher import PasswordHasher
from shieldon.panel.auth.two_factor_policy_store import TwoFactorPolicyStore
from shieldon.panel.firewall.edge_ranges_source import EdgeRangesSource, ShippedEdgeRanges
from shieldon.panel.limits.in_memory_limit_store import InMemoryLimitStore
from shieldon.panel.limits.limit_store import LimitStore
from shieldon.panel.logo.in_memory_logo_store import InMemoryLogoStore
from shieldon.panel.logo.logo_store import LogoStore
from shieldon.panel.sessions.in_memory_session_store import InMemorySessionStore
from shieldon.panel.sessions.session_store import SessionStore
from shieldon.panel.system.system_facts import SystemFacts
from shieldon.pipeline.pipeline_catalog import DEFAULT_STAGES, StageMaker
from shieldon.pipeline.running_pipeline import RunningPipeline
from shieldon.settings.settings_schema import SettingsSchema

_PATH: Final = re.compile(r"(?:/[A-Za-z0-9._~-]+)+")
_COOKIE_NAME: Final = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+")


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class PanelOptions:
    """How the admin panel is set up (PHP: the ``shieldon.panel`` config).

    - ``secret_key``: at least 32 characters, kept secret; the sessions'
      keys in their store are signed with it. Changing it ends every
      session.
    - ``accounts``: where the accounts are (``SqlAccountStore`` to keep
      them; ``InMemoryAccountStore`` for tests).
    - ``sessions``: where the sessions are; in memory by default, which a
      server with several processes cannot share (``SqlSessionStore``).
    - ``limits``: the rate limits' and the sign-in throttle's counters;
      in memory by default (``SqlLimitStore`` for several processes).
    - ``two_factor_policy``: the roles that must use two-factor
      authentication; none by default (``SqlTwoFactorPolicyStore``).
    - ``audit``: the audit log, which the panel writes and the Audit page
      reads; in memory by default (``SqlAuditLog`` to keep it).
    - ``rules``, ``logs``, ``settings``, ``edge_state``, ``components``:
      the firewall's stores (its rules, its log, its stored settings, its
      edge syncs, the components built in the panel), which the panel
      reads; in memory when not given, which only suits the tests: give
      the firewall's own.
    - ``edge_ranges``: where the edge networks' published ranges are read
      and the Edge firewalls page's edits kept: the source the firewall's
      ``Setup.visitors()`` reads (``build()`` gives ``SqlEdgeRanges`` on a
      database; ``ShippedEdgeRanges``, the shipped ones, keeps no edit).
    - ``trusted_edge``: the edge the client's address is read behind
      (``build(trusted_edge=...)``), which the Edge firewalls page shows;
      None when the site gives a ``VisitorFactory`` of its own.
    - ``routes``: the app's own routes (``AppRoutes``), which the probes
      stage lets through; the probe tester says which one answers a path.
    - ``static_settings``: the firewall's configuration, layered over
      ``DEFAULT_SETTINGS`` (the PHP package's config/shieldon.php); the
      stored settings are layered over it. ``schema`` is the editable
      settings' (``SettingsSchema.defaults()``).
    - ``pipeline``: the firewall's ``RunningPipeline`` (``build()`` gives
      ``Setup.pipeline``). The pages then show the stages the firewall
      runs, read the settings and the components through it, and the
      tester builds stages as the firewall does; ``settings``,
      ``static_settings``, ``schema``, ``components``, ``stages`` and
      ``factories`` are not read. Without it the panel arranges ``stages``
      on its own, and the System page warns that it cannot tell whether
      the firewall runs them.
    - ``stages``, ``factories``: the stages and their factories, as
      ``PipelineCatalog`` takes them (``DEFAULT_STAGES``, the PHP
      package's), for a panel given no ``pipeline``.
    - ``edge_http``: how the edge firewalls are reached (``UrllibEdgeHttp``);
      only the System page's network checks call them.
    - ``secret_box``: opens the credentials stored as settings
      (``PanelSecretBox`` on ``secret_key`` by default).
    - ``system``: what the System page says of the install, which the
      configuration fills in (``SystemFacts``).
    - ``logo``: the uploaded logo's store (``InMemoryLogoStore``;
      ``SqlLogoStore`` keeps it for every process); ``logo_url`` the logo
      to show when none was uploaded (an http(s) URL or a path from the
      root).
    - ``path``: where the panel is, ``/shieldon`` by default: the ASGI and
      WSGI apps answer under it, wherever they are mounted.
    - ``session_minutes``: minutes without a request after which a
      sign-in ends (30).
    - ``secure_cookie``: send the session cookie over HTTPS only (True;
      False only for plain-HTTP development).
    - ``cookie_name``: the session cookie's name.
    - ``visitors``: reads the client's address, trusted proxies included,
      as the firewall does (give the middleware's ``VisitorFactory``, or
      the function ``Setup.visitors()`` gives).
    - ``captcha_drivers``: the CAPTCHA drivers the site gives
      (``build(captchas=...)``), the only ones the Settings page offers
      and accepts for ``captcha.driver``; None for the six this port
      builds, as PHP offers them.
    - ``events``: the site's event dispatcher, told of every change the
      panel makes (a ban, an allow, the settings), after the edge sync.
    - ``app_name``: the site's name, the alt text of a custom logo.
    - ``locale``: the language the shell starts in, until the frontend
      takes the one picked.
    - ``hasher``: how new passwords are hashed (600,000 PBKDF2 rounds).
    """

    secret_key: str = field(repr=False)
    accounts: AccountStore
    sessions: SessionStore = field(default_factory=InMemorySessionStore)
    limits: LimitStore = field(default_factory=InMemoryLimitStore)
    two_factor_policy: TwoFactorPolicyStore = field(default_factory=InMemoryTwoFactorPolicyStore)
    audit: AuditLog = field(default_factory=InMemoryAuditLog)
    rules: RuleRepository | None = None
    logs: LogRepository | None = None
    settings: SettingsRepository | None = None
    edge_state: EdgeStateRepository | None = None
    components: ComponentRepository | None = None
    edge_ranges: EdgeRangesSource = field(default_factory=ShippedEdgeRanges)
    routes: AppRoutes | None = None
    static_settings: Mapping[str, object] = field(default_factory=dict)
    schema: SettingsSchema | None = None
    pipeline: RunningPipeline | None = None
    stages: Sequence[str | type | Stage] = DEFAULT_STAGES
    factories: Mapping[str, StageMaker | Stage] | None = None
    edge_http: EdgeHttp | None = None
    secret_box: SecretBox | None = field(default=None, repr=False)
    system: SystemFacts = field(default_factory=SystemFacts)
    logo: LogoStore = field(default_factory=InMemoryLogoStore)
    path: str = "/shieldon"
    session_minutes: int = 30
    secure_cookie: bool = True
    cookie_name: str = "shieldon_session"
    visitors: VisitorSource = field(default_factory=VisitorFactory)
    trusted_edge: TrustedEdge | None = None
    captcha_drivers: tuple[str, ...] | None = None
    events: EventDispatcherInterface | None = None
    app_name: str = "Shieldon"
    locale: PanelLocale = PanelLocale.ENGLISH
    logo_url: str | None = None
    clock: Clock = field(default_factory=SystemClock)
    hasher: PasswordHasher = field(default_factory=PasswordHasher)

    MIN_SECRET_KEY: ClassVar[int] = 32

    def __post_init__(self) -> None:
        """Raise ValueError for a short secret key, a bad path, cookie name or minutes."""
        check_secret_key(self.secret_key)
        check_path(self.path)
        check_cookie_name(self.cookie_name)
        check_session_minutes(self.session_minutes)

        # A plain string ("zh_TW") is taken too, and checked.
        object.__setattr__(self, "locale", PanelLocale(self.locale))


# The checks of PanelOptions, each raising ValueError, which the
# configuration (shieldon.config) also runs to name the key at fault.


def check_secret_key(secret_key: str) -> None:
    if len(secret_key) < PanelOptions.MIN_SECRET_KEY:
        msg = (
            f"The panel's secret_key must have at least {PanelOptions.MIN_SECRET_KEY} "
            'characters; make one with: python -c "import secrets; '
            'print(secrets.token_urlsafe(48))"'
        )
        raise ValueError(msg)


def check_path(path: str) -> None:
    if _PATH.fullmatch(path) is None:
        msg = (
            'The panel\'s path is "/" and one or more segments of letters, digits, '
            f'".", "_", "~" or "-", with no "/" at the end, "{path}" given.'
        )
        raise ValueError(msg)


def check_cookie_name(cookie_name: str) -> None:
    if _COOKIE_NAME.fullmatch(cookie_name) is None:
        msg = f'"{cookie_name}" is not a cookie name.'
        raise ValueError(msg)


def check_session_minutes(session_minutes: int) -> None:
    if isinstance(session_minutes, bool) or session_minutes < 1:
        msg = f"session_minutes must be 1 or more, {session_minutes} given."
        raise ValueError(msg)
