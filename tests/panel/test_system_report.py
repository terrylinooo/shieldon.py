"""The System page: the rows, where the data is kept, and the health checks."""

import sqlite3
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from tests.fakes.databases import connect
from tests.fakes.panels import SEED, make_panel
from tests.panel.test_read_pages import Unreadable, UnreadableSyncs

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.edge.edge_sync_result import EdgeSyncResult
from shieldon.enums.health_status import HealthStatus
from shieldon.panel.accounts.in_memory_account_store import InMemoryAccountStore
from shieldon.panel.assets import PanelAssets
from shieldon.panel.auth.in_memory_two_factor_policy_store import InMemoryTwoFactorPolicyStore
from shieldon.panel.panel import Panel
from shieldon.panel.system.doctor import Doctor
from shieldon.panel.system.health_report import HealthReport
from shieldon.panel.system.system_facts import SystemFacts
from shieldon.panel.system.system_report import SystemReport
from shieldon.settings.invalid_setting import InvalidSetting
from shieldon.settings.setting import _Normalizer
from shieldon.storage.in_memory_edge_state_repository import InMemoryEdgeStateRepository
from shieldon.storage.in_memory_settings_repository import InMemorySettingsRepository
from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_log_repository import SqlLogRepository
from shieldon.storage.sql.sql_rule_repository import SqlRuleRepository
from shieldon.storage.sql.sql_settings_repository import SqlSettingsRepository

NOW_AT = datetime.fromisoformat(SEED["now"])


class Failing:
    """An edge that cannot be read: its credentials are refused."""

    def send(self, *args: object, **kwargs: object) -> Any:
        raise OSError("refused")


def report(panel: Panel, facts: SystemFacts | None = None, **parts: Any) -> SystemReport:
    facts = facts if facts is not None else SystemFacts()
    doctor = Doctor(
        panel.firewall,
        panel.accounts,
        parts.get("audit", panel.options.audit),
        parts.get("assets", PanelAssets()),
        facts,
        30,
    )

    return SystemReport(
        panel.firewall,
        doctor,
        facts,
        parts.get("policy", InMemoryTwoFactorPolicyStore()),
        "/shieldon",
        30,
    )


def checks(panel: Panel, network: bool = False, **parts: Any) -> list[tuple[str, str, str]]:
    health = report(panel, **parts).to_json(network)["health"]
    assert isinstance(health, dict)

    return [(check["label"], check["status"], check["detail"]) for check in health["checks"]]


def rows(data: dict[str, object], section: str) -> dict[str, Any]:
    listed = data[section]
    assert isinstance(listed, list)

    return {row["id"]: row for row in listed}


def test_counts_the_checks_by_status() -> None:
    health = HealthReport()
    health.add("A", HealthStatus.OK, "fine")
    health.add("", HealthStatus.WARN, "but")

    assert health.counts() == {"ok": 1, "warn": 1, "fail": 0, "skip": 0}
    assert [check.to_json() for check in health.checks()][1] == {
        "label": "",
        "status": "warn",
        "detail": "but",
    }


def test_asks_each_edge_for_its_list_in_the_network_checks() -> None:
    panel, _ = make_panel()

    assert ("Edge cloudflare", "ok", "Cloudflare answered: 3 held") in checks(panel, True)


def test_says_why_an_edge_did_not_answer() -> None:
    panel, _ = make_panel(edge_http=Failing())

    assert ("Edge cloudflare", "fail", "OSError") in checks(panel, True)


def test_names_an_edge_that_cannot_be_built() -> None:
    settings = InMemorySettingsRepository()
    settings.put({"edge.drivers": ["cloudflare", "azure", "akamai"], "edge.dry_run": True})
    panel, _ = make_panel(settings=settings, edge_state=InMemoryEdgeStateRepository())
    found = checks(panel)

    assert (
        "Edge cloudflare",
        "fail",
        "The Cloudflare edge has no credentials: set them on the panel's Edge firewalls page or"
        " in the configuration (edge.providers.cloudflare).",
    ) in found
    assert (
        "Edge akamai",
        "fail",
        '"akamai" is not an edge driver; use cloudflare, aws, google, azure.',
    ) in found
    assert (
        "Edge dry run",
        "warn",
        "edge.dry_run is on: syncs only report what they would change",
    ) in found
    assert found[-1][:2] == ("Edge sync state", "warn")
    assert rows(report(panel).to_json(), "features")["edge_azure"]["value"] == "incomplete"


def test_warns_of_an_edge_sync_that_failed() -> None:
    state = InMemoryEdgeStateRepository()
    state.record(EdgeSyncResult("cloudflare", "Cloudflare", False, error="refused"), NOW_AT)
    panel, _ = make_panel(edge_state=state)

    assert checks(panel)[-1] == (
        "Edge sync state",
        "warn",
        "the last sync failed for cloudflare: the Edge firewalls page says why",
    )


def test_says_so_when_no_edge_is_on() -> None:
    settings = InMemorySettingsRepository()
    settings.put({"captcha.driver": "image"})
    panel, _ = make_panel(settings=settings)
    found = checks(panel)

    assert ("Edge firewalls", "ok", "none switched on (edge.drivers)") in found
    assert ("Settings", "ok", "1 stored over the configuration") in found
    # The seed's two components are off until the stored switches turn them on.
    assert ("Pipeline", "ok", "8 of 15 stages switched on") in found
    assert not [check for check in found if check[0] == "Edge sync state"]


def test_fails_each_store_that_cannot_be_read() -> None:
    panel, _ = make_panel(rules=Unreadable(), edge_state=UnreadableSyncs())
    found = checks(panel, audit=Unreadable())

    assert ("", "fail", 'the rules cannot be read (OSError): run "shieldon migrate"') in found
    assert ("", "fail", 'the audit log cannot be read (OSError): run "shieldon migrate"') in found
    assert (
        "Edge sync state",
        "warn",
        'cannot be read, so the panel shows no sync: run "shieldon migrate"',
    ) in found


def test_stops_at_settings_that_cannot_be_read() -> None:
    panel, _ = make_panel(settings=Unreadable())
    data = report(panel).to_json()
    health = data["health"]
    assert isinstance(health, dict)

    assert ("Settings", "fail", "OSError") in [
        (check["label"], check["status"], check["detail"]) for check in health["checks"]
    ]
    assert rows(data, "features")["captcha_driver"]["value"] is None
    assert rows(data, "features")["pipeline"]["value"] is None


def test_names_the_setting_that_does_not_fit() -> None:
    settings = InMemorySettingsRepository()
    settings.put({"captcha.driver": 3})
    panel, _ = make_panel(settings=settings)
    detail = next(check[2] for check in checks(panel) if check[0] == "Settings")

    assert "captcha.driver" in detail


def azure(secret: str) -> dict[str, object]:
    return {"edge": {"providers": {"azure": {"client_secret": secret}}}}


def test_never_shows_a_credential_that_does_not_fit(monkeypatch: pytest.MonkeyPatch) -> None:
    secret = "do-not-show-" + "x" * 70_000
    panel, _ = make_panel(static_settings=azure(secret))
    detail = next(check[2] for check in checks(panel) if check[0] == "Settings")

    assert detail == (
        "edge.providers.azure.client_secret does not fit its setting"
        " (a credential: its value is not shown)"
    )

    # Even a validator that would quote the value: only the key is shown.
    def quoting(self: object, value: object) -> str:
        raise InvalidSetting(f"bad {value!s:.40}", "edge.providers.azure.client_secret")

    monkeypatch.setattr(_Normalizer, "_secret", quoting)
    panel, _ = make_panel(static_settings=azure("do-not-show"))
    detail = next(check[2] for check in checks(panel) if check[0] == "Settings")

    assert "do-not-show" not in detail


def test_warns_when_no_one_can_sign_in(tmp_path: Path) -> None:
    panel, _ = make_panel(accounts=InMemoryAccountStore())
    found = checks(panel, assets=PanelAssets(tmp_path))

    assert (
        "Admin panel sign-in",
        "warn",
        'no Owner yet, so no one can sign in: run "shieldon admin create"',
    ) in found
    assert (
        "Admin panel files",
        "warn",
        "the build is missing: run scripts/panel-check.sh in a checkout",
    ) in found


def test_fails_the_sign_in_when_the_accounts_cannot_be_read() -> None:
    panel, _ = make_panel(accounts=Unreadable())

    assert (
        "Admin panel sign-in",
        "fail",
        'the accounts cannot be read, so no one can sign in: run "shieldon migrate"',
    ) in checks(panel)


def test_warns_of_a_database_kept_in_memory() -> None:
    panel, _ = make_panel()
    found = checks(panel, facts=SystemFacts(database="memory"))

    assert found[0][:2] == ("Database", "warn")


@pytest.fixture
def connection() -> Iterator[sqlite3.Connection]:
    opened = connect()
    yield opened
    opened.close()


def test_reports_the_configuration_s_stores_and_variables(connection: sqlite3.Connection) -> None:
    db = Database(connection, "app_")
    panel, _ = make_panel(
        rules=SqlRuleRepository(db, FrozenClock(NOW_AT)),
        logs=SqlLogRepository(db),
        settings=SqlSettingsRepository(db),
        edge_state=InMemoryEdgeStateRepository(),
    )
    facts = SystemFacts(
        database="sqlite",
        prefix="app_",
        counters="database",
        variables={
            "database.driver": ("SHIELDON_DB_DRIVER", "sqlite"),
            "panel.secret_key": ("SHIELDON_PANEL_SECRET_KEY", None),
            "panel.session_minutes": ("SHIELDON_PANEL_SESSION_MINUTES", 30),
            "panel.secure_cookie": ("SHIELDON_PANEL_SECURE_COOKIE", True),
            "edge.drivers": ("SHIELDON_EDGE_DRIVERS", ["cloudflare", "aws"]),
            "other": ("SHIELDON_OTHER", {"a": 1}),
        },
        config_file="/etc/shieldon.json",
    )
    data = report(panel, facts).to_json()
    variables = rows(data, "variables")
    storage = rows(data, "storage")

    assert data["config_file"] == "/etc/shieldon.json"
    assert checks(panel, facts=facts)[0] == ("Database", "ok", "sqlite, tables prefixed app_")
    assert [(row["value"], row["kind"]) for row in variables.values()] == [
        ("sqlite", "text"),
        (False, "secret"),
        (30, "number"),
        (True, "bool"),
        ("cloudflare, aws", "text"),
        ("{'a': 1}", "text"),
    ]
    assert storage["counters"] == {
        "id": "counters",
        "type": "database",
        "store": "database",
        "driver": "sqlite",
        "table": "app_counters",
        "class": None,
        "status": "single_server",
        "config": "counters.driver",
    }
    assert storage["rules"]["table"] == "app_rules"
    assert storage["rules"]["status"] == "single_server"


@pytest.mark.parametrize(
    ("database", "counters", "status"),
    [
        ("mysql", "cache", "shared"),
        ("pgsql", "memory", "per_request"),
        ("memory", "database", "per_request"),
    ],
)
def test_names_how_each_store_is_shared(database: str, counters: str, status: str) -> None:
    panel, _ = make_panel()
    storage = rows(
        report(panel, SystemFacts(database=database, counters=counters)).to_json(), "storage"
    )

    assert storage["counters"]["status"] == status
    assert storage["rules"]["status"] == "per_request"
    assert storage["rules"]["table"] is None


def test_names_the_class_of_a_store_given_in_code() -> None:
    panel, _ = make_panel(rules=Unreadable())
    rule = rows(report(panel, SystemFacts(database="mysql")).to_json(), "storage")["rules"]

    assert rule["class"] == "Unreadable"
    assert rule["status"] == "custom"


def test_names_an_unknown_database_driver(connection: sqlite3.Connection) -> None:
    db = Database(connection, "")
    panel, _ = make_panel(rules=SqlRuleRepository(db, FrozenClock(NOW_AT)))
    rule = rows(report(panel, SystemFacts(database="oracle")).to_json(), "storage")["rules"]

    assert rule["status"] == "unknown"


def test_leaves_the_two_factor_policy_out_when_it_cannot_be_read() -> None:
    panel, _ = make_panel()
    features = rows(report(panel, policy=Unreadable()).to_json(), "features")

    assert features["two_factor"]["value"] is None
