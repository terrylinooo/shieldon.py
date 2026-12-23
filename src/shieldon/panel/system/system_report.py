"""How this install is set up and whether it is healthy: the System page."""

import platform
from typing import Final, final

from shieldon._version import version
from shieldon.contracts.log_repository import LogRepository
from shieldon.contracts.rule_repository import RuleRepository
from shieldon.contracts.settings_repository import SettingsRepository
from shieldon.enums.storage_status import StorageStatus
from shieldon.panel.auth.two_factor_policy_store import TwoFactorPolicyStore
from shieldon.panel.firewall.edge_setup import DRIVERS
from shieldon.panel.firewall.panel_firewall import PanelFirewall
from shieldon.panel.system.doctor import Doctor
from shieldon.panel.system.system_facts import SystemFacts
from shieldon.settings.settings import Settings
from shieldon.storage.in_memory_log_repository import InMemoryLogRepository
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository
from shieldon.storage.in_memory_settings_repository import InMemorySettingsRepository
from shieldon.storage.sql.sql_log_repository import SqlLogRepository
from shieldon.storage.sql.sql_rule_repository import SqlRuleRepository
from shieldon.storage.sql.sql_settings_repository import SqlSettingsRepository

type Row = dict[str, object]

# The pages a row can be changed on.
PAGE_SETTINGS: Final = "settings"
PAGE_EDGE: Final = "edge"
PAGE_USERS: Final = "users"
PAGE_COMPONENTS: Final = "components"
# The configuration's name when no file was read: the page says "Every
# variable {file} reads".
CONFIGURATION: Final = "ShieldonConfig"
# The SQL tables of the firewall's stores, without the prefix.
_TABLES: Final = {"rules": "rules", "logs": "logs", "settings": "settings"}


@final
class SystemReport:
    """How this install is set up and whether it is healthy (PHP: System\\SystemReport).

    The contract's ``SystemInfo``, in this port's own terms (its
    ``x-shieldon-ecosystem`` fields): the install (Shieldon's and
    Python's versions, the panel), the features in force, the
    configuration's environment variables, where each kind of data is
    kept, and the health checks (``Doctor``). Read only, and a secret is
    only ever "set" or not.

    The rows keep the PHP package's ids where they mean the same here:
    ``php`` is the Python runtime and ``laravel`` the server interface,
    which this port's frontend copy labels so (PANEL.md). The rows about
    Laravel alone (debug mode, cached routes and configuration, the queue),
    the REST API and the MCP server (a later phase) and the alerts (sent by
    the firewall's own code, not configured here) are left out.
    """

    __slots__ = ("_doctor", "_facts", "_firewall", "_path", "_policy", "_session_minutes")

    def __init__(
        self,
        firewall: PanelFirewall,
        doctor: Doctor,
        facts: SystemFacts,
        policy: TwoFactorPolicyStore,
        path: str,
        session_minutes: int,
    ) -> None:
        self._firewall = firewall
        self._doctor = doctor
        self._facts = facts
        self._policy = policy
        self._path = path
        self._session_minutes = session_minutes

    def to_json(self, network: bool = False) -> dict[str, object]:
        try:
            settings: Settings | None = self._firewall.settings.load()
        except Exception:
            settings = None  # The health checks say why.

        health = self._doctor.run(network)

        return {
            "install": self._install(),
            "features": self._features(settings),
            "variables": self._variables(),
            "storage": self._storage(),
            "health": {
                "network": network,
                "counts": health.counts(),
                "checks": [check.to_json() for check in health.checks()],
            },
            "config_file": self._facts.config_file or CONFIGURATION,
        }

    def _install(self) -> list[Row]:
        return [
            row("shieldon", version()),
            row("php", f"{platform.python_version()} ({platform.python_implementation()})"),
            row("laravel", "ASGI, WSGI"),
            row(
                "app_key",
                True,  # The panel is served only with one.
                "secret",
                config="panel.secret_key",
                env="SHIELDON_PANEL_SECRET_KEY",
            ),
            row("panel_path", self._path, config="panel.path", env="SHIELDON_PANEL_PATH"),
            row("auth_mode", "shieldon", "status"),
            row(
                "session_minutes",
                self._session_minutes,
                "number",
                config="panel.session_minutes",
                env="SHIELDON_PANEL_SESSION_MINUTES",
            ),
        ]

    def _features(self, settings: Settings | None) -> list[Row]:
        static = self._firewall.settings.static()
        logs = static.get("logs")

        return [
            row("firewall", static.get("enabled", True) is not False, "bool", config="enabled"),
            row(
                "logs",
                not (isinstance(logs, dict) and logs.get("enabled") is False),
                "bool",
                config="logs.enabled",
            ),
            _setting("log_retention", "logs.retention_days", "number", settings),
            _setting("captcha_driver", "captcha.driver", "text", settings),
            *self._pipeline(settings),
            _setting("edge_drivers", "edge.drivers", "text", settings, page=PAGE_EDGE),
            *self._edge_providers(settings),
            _setting("edge_dry_run", "edge.dry_run", "bool", settings, page=PAGE_EDGE),
            row("two_factor", self._two_factor(), "text", page=PAGE_USERS),
        ]

    def _pipeline(self, settings: Settings | None) -> list[Row]:
        layout = None if settings is None else self._firewall.catalog.layout(settings)

        overrides = None if layout is None else layout.overrides()
        switched = (
            []
            if overrides is None
            else [
                part
                for part in (
                    "on: " + ", ".join(overrides["enabled"]) if overrides["enabled"] else None,
                    "off: " + ", ".join(overrides["disabled"]) if overrides["disabled"] else None,
                )
                if part is not None
            ]
        )

        return [
            row(
                "pipeline",
                None if layout is None else f"{len(layout.enabled())} of {len(layout.entries)}",
                config="PanelOptions.stages",
                page=PAGE_COMPONENTS,
                stored=layout is not None and layout.stored,
            ),
            row(
                "pipeline_overrides",
                "; ".join(switched) if switched else None,
                config="pipeline.enabled, pipeline.disabled",
                page=PAGE_COMPONENTS,
                stored=bool(switched),
            ),
        ]

    def _edge_providers(self, settings: Settings | None) -> list[Row]:
        edge = self._firewall.edge
        listed = [] if settings is None else edge.drivers(settings)

        built = edge.providers(settings)[0] if settings is not None and listed else {}

        return [
            row(
                f"edge_{name}",
                "off" if name not in listed else "ready" if name in built else "incomplete",
                "status",
                page=PAGE_EDGE,
            )
            for name in DRIVERS
        ]

    def _two_factor(self) -> str | None:
        try:
            return ", ".join(role.value for role in self._policy.roles())
        except Exception:
            return None

    def _variables(self) -> list[Row]:
        rows: list[Row] = []

        for key, (name, value) in self._facts.variables.items():
            secret = key.endswith("secret_key")
            rows.append(
                row(
                    name,
                    value is not None and value != "" if secret else _plain(value),
                    "secret" if secret else _kind(value),
                    config=key,
                    env=name,
                )
            )

        return rows

    def _storage(self) -> list[Row]:
        facts = self._facts
        firewall = self._firewall
        entries: list[Row] = []

        if facts.counters is not None:
            counters = facts.counters
            database = counters == "database" and facts.database not in {None, "memory"}
            entries.append(
                {
                    "id": "counters",
                    "type": "database" if database else "cache",
                    "store": counters,
                    "driver": facts.database if database else counters,
                    "table": _table(facts, "counters") if database else None,
                    "class": None,
                    "status": (
                        _database_status(facts.database)
                        if database
                        else StorageStatus.SHARED
                        if counters == "cache"
                        else StorageStatus.PER_REQUEST
                    ).value,
                    "config": "counters.driver",
                }
            )

        entries.append(self._table("rules", firewall.rules))
        entries.append(self._table("logs", firewall.logs))
        entries.append(self._table("settings", firewall.settings.repository))

        return entries

    def _table(
        self,
        id: str,
        store: RuleRepository | LogRepository | SettingsRepository,
    ) -> Row:
        facts = self._facts
        known = isinstance(
            store,
            SqlRuleRepository
            | SqlLogRepository
            | SqlSettingsRepository
            | InMemoryRuleRepository
            | InMemoryLogRepository
            | InMemorySettingsRepository,
        )
        memory = isinstance(
            store, InMemoryRuleRepository | InMemoryLogRepository | InMemorySettingsRepository
        )

        if not known or facts.database is None:
            return {
                "id": id,
                "type": "database",
                "store": None,
                "driver": "memory" if memory and known else None,
                "table": None,
                "class": None if memory and known else type(store).__qualname__,
                "status": (
                    StorageStatus.PER_REQUEST if memory and known else StorageStatus.CUSTOM
                ).value,
                "config": "database.driver",
            }

        return {
            "id": id,
            "type": "database",
            "store": facts.database,
            "driver": facts.database,
            "table": None if memory else _table(facts, _TABLES[id]),
            "class": None,
            "status": (
                StorageStatus.PER_REQUEST if memory else _database_status(facts.database)
            ).value,
            "config": "database.driver",
        }


def row(
    id: str,
    value: object,
    kind: str = "text",
    *,
    config: str | None = None,
    env: str | None = None,
    page: str | None = None,
    stored: bool = False,
    command: str | None = None,
) -> Row:
    """A row of the System page (the contract's ``SystemRow``)."""
    return {
        "id": id,
        "value": value,
        "kind": kind,
        "config": config,
        "env": env,
        "page": page,
        "stored": stored,
        "command": command,
    }


def _setting(
    id: str, key: str, kind: str, settings: Settings | None, *, page: str = PAGE_SETTINGS
) -> Row:
    return row(
        id,
        None if settings is None else _plain(settings.get(key)),
        kind,
        config=key,
        page=page,
        stored=settings is not None and settings.is_stored(key),
    )


def _plain(value: object) -> str | int | float | bool | None:
    """A value as one cell: a list joined with ", ", anything else not scalar as its text."""
    if value is None or isinstance(value, str | int | float | bool):
        return value

    if isinstance(value, list):
        return ", ".join(str(item) for item in value)

    return str(value)


def _kind(value: object) -> str:
    if isinstance(value, bool):
        return "bool"

    return "number" if isinstance(value, int | float) else "text"


def _table(facts: SystemFacts, table: str) -> str:
    return f"{facts.prefix or ''}{table}"


def _database_status(driver: str | None) -> StorageStatus:
    if driver == "sqlite":
        return StorageStatus.SINGLE_SERVER

    return StorageStatus.DATABASE if driver in {"mysql", "pgsql"} else StorageStatus.UNKNOWN
