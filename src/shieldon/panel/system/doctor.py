"""The System page's health checks: what ``php artisan shieldon:doctor`` checks in PHP."""

from collections.abc import Callable
from datetime import UTC
from typing import final

from shieldon.enums.health_status import HealthStatus
from shieldon.enums.setting_type import SettingType
from shieldon.logs.log_query import LogQuery
from shieldon.panel.accounts.accounts import Accounts
from shieldon.panel.assets import PanelAssets
from shieldon.panel.audit.audit_query import AuditQuery
from shieldon.panel.audit.panel_audit import AuditLog
from shieldon.panel.firewall.edge_setup import DRIVERS, describe
from shieldon.panel.firewall.panel_firewall import PanelFirewall
from shieldon.panel.system.health_report import HealthReport
from shieldon.panel.system.system_facts import SystemFacts
from shieldon.settings.invalid_setting import InvalidSetting
from shieldon.settings.settings import Settings

# What a store that cannot be read most likely needs.
_MIGRATE = 'run "shieldon migrate"'


@final
class Doctor:
    """The System page's health checks (PHP: System\\Doctor, ``shieldon:doctor``).

    The checks that make sense for this port: each store can be read, the
    settings fit their schema, the pipeline, the panel's sign-in and its
    built files, and the edge firewalls. With ``network`` each edge
    provider is also asked for its list (``EdgeBlocklist.read()``), as
    ``shieldon:doctor --edge`` does; nothing else calls the network. A
    detail never holds a credential: the edge's messages are its safe ones.
    """

    __slots__ = ("_accounts", "_assets", "_audit", "_facts", "_firewall", "_session_minutes")

    def __init__(
        self,
        firewall: PanelFirewall,
        accounts: Accounts,
        audit: AuditLog,
        assets: PanelAssets,
        facts: SystemFacts,
        session_minutes: int,
    ) -> None:
        self._firewall = firewall
        self._accounts = accounts
        self._audit = audit
        self._assets = assets
        self._facts = facts
        self._session_minutes = session_minutes

    def run(self, network: bool = False) -> HealthReport:
        out = HealthReport()
        self._check_stores(out)
        settings = self._check_settings(out)

        if settings is not None:
            self._check_pipeline(out, settings)

        self._check_panel(out)

        if settings is not None:
            self._check_edge(out, settings, network)

        return out

    def _check_stores(self, out: HealthReport) -> None:
        database = self._facts.database
        firewall = self._firewall

        if database == "memory":
            out.add(
                "Database",
                HealthStatus.WARN,
                "memory: everything is lost when the process ends, and each process keeps its own;"
                " set database.driver (SHIELDON_DB_DRIVER) to sqlite, mysql or pgsql",
            )
        else:
            name = "the stores given in code" if database is None else database
            prefix = "" if self._facts.prefix is None else f", tables prefixed {self._facts.prefix}"
            out.add("Database", HealthStatus.OK, f"{name}{prefix}")

        reads: list[tuple[str, Callable[[], object]]] = [
            ("rules", firewall.rules.count),
            ("firewall log", lambda: firewall.logs.count(LogQuery(limit=1))),
            ("settings", firewall.settings.repository.all),
            ("edge sync state", firewall.edge_state.syncs),
            ("panel accounts", self._accounts.all),
            ("audit log", lambda: self._audit.count(AuditQuery(limit=1))),
        ]

        for what, read in reads:
            try:
                read()
            except Exception as error:
                out.add(
                    "",
                    HealthStatus.FAIL,
                    f"the {what} cannot be read ({type(error).__name__}): {_MIGRATE}",
                )

    def _check_settings(self, out: HealthReport) -> Settings | None:
        try:
            settings = self._firewall.settings.load()
            stored = self._firewall.settings.repository.all()
        except Exception as error:
            out.add("Settings", HealthStatus.FAIL, self._says(error))

            return None

        known = [key for key in stored if self._firewall.settings.schema.has(key)]
        out.add(
            "Settings",
            HealthStatus.OK,
            f"{len(known)} stored over the configuration" if known else "the configuration's",
        )

        return settings

    def _check_pipeline(self, out: HealthReport, settings: Settings) -> None:
        layout = self._firewall.catalog.layout(settings)
        out.add(
            "Pipeline",
            HealthStatus.OK,
            f"{len(layout.enabled())} of {len(layout.entries)} stages switched on"
            + (", the order stored on the Rule components page" if layout.stored else ""),
        )

        if layout.unknown:
            out.add(
                "",
                HealthStatus.WARN,
                "the stored order names stages this port does not have, left out: "
                + ", ".join(layout.unknown),
            )

        self._check_in_force(out)

    def _check_in_force(self, out: HealthReport) -> None:
        """Whether the firewall runs the stages as stored here, and whether they can be built."""
        firewall = self._firewall
        pipeline = firewall.pipeline

        if not firewall.runs_firewall:
            out.add(
                "",
                HealthStatus.WARN,
                "the panel was not given the firewall's pipeline (PanelOptions.pipeline, which "
                "build() sets), so it cannot tell whether the firewall runs this order and "
                "these switches",
            )
        elif pipeline.bypassed:
            out.add(
                "",
                HealthStatus.WARN,
                "the firewall this process made runs a pipeline built in code "
                "(Setup.firewall(pipeline)): the order and the switches stored here do not "
                "apply to it",
            )
        else:
            try:
                state = pipeline.current()
            except Exception as error:
                out.add(
                    "",
                    HealthStatus.FAIL,
                    "the stages in force cannot be built, so every request through the "
                    f"firewall fails: {self._says(error)}",
                )
            else:
                out.add(
                    "",
                    HealthStatus.OK,
                    f"the stored layout builds {len(state.stages())} stages, which "
                    "Setup.firewall() runs, rebuilt on the next request after a change "
                    "(a Firewall built by hand, or a pipeline given in another process, "
                    "cannot be seen from here)",
                )

    def _check_panel(self, out: HealthReport) -> None:
        if self._assets.script() is None:
            out.add(
                "Admin panel files",
                HealthStatus.WARN,
                "the build is missing: run scripts/panel-check.sh in a checkout",
            )
        else:
            out.add("Admin panel files", HealthStatus.OK, "bundled with the package")

        try:
            owner = self._accounts.has_owner()
        except Exception:
            out.add(
                "Admin panel sign-in",
                HealthStatus.FAIL,
                f"the accounts cannot be read, so no one can sign in: {_MIGRATE}",
            )

            return

        if owner:
            out.add(
                "Admin panel sign-in",
                HealthStatus.OK,
                f"Shieldon accounts, sessions end after {self._session_minutes} idle minutes",
            )
        else:
            out.add(
                "Admin panel sign-in",
                HealthStatus.WARN,
                'no Owner yet, so no one can sign in: run "shieldon admin create"',
            )

    def _check_edge(self, out: HealthReport, settings: Settings, network: bool) -> None:
        edge = self._firewall.edge
        drivers = edge.drivers(settings)

        if not drivers:
            out.add("Edge firewalls", HealthStatus.OK, "none switched on (edge.drivers)")
        else:
            built, failed = edge.providers(settings)

            for name in drivers:
                label = f"Edge {name}"

                if name in failed:
                    out.add(label, HealthStatus.FAIL, failed[name])
                elif not network:
                    out.add(
                        label,
                        HealthStatus.OK,
                        f"{DRIVERS[name]}, credentials set (the network checks read its list)",
                    )
                else:
                    try:
                        held = built[name].read().count()
                    except Exception as error:
                        out.add(label, HealthStatus.FAIL, describe(error))
                    else:
                        out.add(label, HealthStatus.OK, f"{DRIVERS[name]} answered: {held} held")

        if settings.boolean("edge.dry_run", False):
            out.add(
                "Edge dry run",
                HealthStatus.WARN,
                "edge.dry_run is on: syncs only report what they would change",
            )

        self._check_syncs(out, drivers)

    def _check_syncs(self, out: HealthReport, drivers: list[str]) -> None:
        try:
            syncs = self._firewall.edge_state.syncs()
        except Exception:
            out.add(
                "Edge sync state",
                HealthStatus.WARN,
                f"cannot be read, so the panel shows no sync: {_MIGRATE}",
            )

            return

        if not drivers:
            return

        if not syncs:
            out.add(
                "Edge sync state",
                HealthStatus.WARN,
                "no sync yet: run SyncEdge from a scheduled job (the README's edge firewalls)",
            )

            return

        failed = [record.name for record in syncs if not record.succeeded()]

        if failed:
            out.add(
                "Edge sync state",
                HealthStatus.WARN,
                f"the last sync failed for {', '.join(failed)}: the Edge firewalls page says why",
            )
        else:
            last = max(record.synced_at for record in syncs).astimezone(UTC)
            out.add(
                "Edge sync state",
                HealthStatus.OK,
                f"last sync {last.strftime('%Y-%m-%d %H:%M')} UTC, every provider in step",
            )

    def _says(self, error: Exception) -> str:
        """What a failure of the configuration says: its own message names the setting at fault.

        For a credential (``SettingType.SECRET``) only its key and a fixed
        message: whatever a validator writes, no part of the value is shown.
        """
        schema = self._firewall.settings.schema
        key = error.key if isinstance(error, InvalidSetting) else None

        if key is not None and schema.has(key) and schema.setting(key).type is SettingType.SECRET:
            return f"{key} does not fit its setting (a credential: its value is not shown)"

        return str(error) if isinstance(error, ValueError) else type(error).__name__
