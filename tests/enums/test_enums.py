"""The enums' own methods, ahead of the PHP tests that use them in later stages."""

import re
import sqlite3
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path

import pytest

from shieldon.enums.access_action import AccessAction
from shieldon.enums.access_resource import AccessResource
from shieldon.enums.action import Action
from shieldon.enums.alert_kind import AlertKind
from shieldon.enums.audit_actor_type import AuditActorType
from shieldon.enums.audit_event import AuditEvent
from shieldon.enums.aws_waf_scope import AwsWafScope
from shieldon.enums.azure_match_variable import AzureMatchVariable
from shieldon.enums.azure_waf_policy_type import AzureWafPolicyType
from shieldon.enums.challenge_outcome import ChallengeOutcome
from shieldon.enums.component_action import ComponentAction
from shieldon.enums.component_match import ComponentMatch
from shieldon.enums.condition_field import ConditionField
from shieldon.enums.condition_operator import ConditionOperator
from shieldon.enums.database_driver import DatabaseDriver
from shieldon.enums.dialect import Dialect
from shieldon.enums.edge_exclusion import EdgeExclusion
from shieldon.enums.finding_severity import FindingSeverity
from shieldon.enums.health_status import HealthStatus
from shieldon.enums.ip_family import IpFamily
from shieldon.enums.logo_format import LogoFormat
from shieldon.enums.logo_problem import LogoProblem
from shieldon.enums.order_problem import OrderProblem
from shieldon.enums.panel_locale import PanelLocale
from shieldon.enums.reason import Reason
from shieldon.enums.role import Role
from shieldon.enums.rule_type import RuleType
from shieldon.enums.setting_type import SettingType
from shieldon.enums.stage_cost import StageCost
from shieldon.enums.stage_kind import StageKind
from shieldon.enums.stage_source import StageSource
from shieldon.enums.storage_status import StorageStatus
from shieldon.enums.store_driver import StoreDriver
from shieldon.enums.trial_outcome import TrialOutcome
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.enums.two_factor_method import TwoFactorMethod
from shieldon.events.ban_escalated import BanEscalated
from shieldon.events.ip_banned import IpBanned
from shieldon.inspection.visitor import Visitor
from shieldon.rules.rule import Rule

ENUMS = Path(__file__).resolve().parents[2] / "src" / "shieldon" / "enums"


def test_gives_each_resource_its_actions_and_permission_strings() -> None:
    assert AccessResource.LOGS.actions() == [AccessAction.VIEW, AccessAction.EXPORT]
    assert AccessResource.EDGE.permission(AccessAction.SYNC) == "edge:sync"
    assert AccessResource("api_keys") is AccessResource.API_KEYS


def test_ranks_stage_costs_from_cheapest_to_dearest() -> None:
    assert StageCost.MEMORY.rank() == 0
    assert StageCost.DATABASE.rank() == 1
    assert StageCost.COUNTERS.rank() == 2
    assert StageCost.DNS.rank() == 3


def test_maps_a_component_action_to_its_verdict() -> None:
    assert [action.verdict() for action in ComponentAction] == [
        Action.ALLOW,
        Action.DENY,
        Action.CHALLENGE,
    ]


def test_lists_the_operators_of_each_condition_field_first_offered_first() -> None:
    assert {field: field.operators()[0] for field in ConditionField} == {
        ConditionField.PATH: ConditionOperator.PREFIX,
        ConditionField.METHOD: ConditionOperator.EQUALS,
        ConditionField.HEADER: ConditionOperator.PRESENT,
        ConditionField.USER_AGENT: ConditionOperator.CONTAINS,
        ConditionField.IP: ConditionOperator.IN_RANGE,
    }
    assert ConditionField.HEADER.operators() == [
        ConditionOperator.PRESENT,
        ConditionOperator.EQUALS,
        ConditionOperator.CONTAINS,
    ]


def test_serves_each_logo_format_with_its_content_type() -> None:
    assert [f.mime_type() for f in LogoFormat] == [
        "image/png",
        "image/jpeg",
        "image/webp",
        "image/svg+xml",
    ]


def test_grades_order_problems_and_says_which_need_a_password() -> None:
    errors = {p for p in OrderProblem if p.severity() is FindingSeverity.ERROR}
    confirm = {p for p in OrderProblem if p.needs_confirmation()}

    assert errors == {
        OrderProblem.ALLOW_AFTER_FILTER,
        OrderProblem.MANUAL_RULES_SHADOWED,
        OrderProblem.BANS_SKIPPED,
        OrderProblem.ALLOW_LIST_SHADOWED,
    }
    assert confirm == {
        OrderProblem.CUSTOM_BANS_SKIPPED,
        OrderProblem.CUSTOM_ALLOW_BEFORE_IP,
        OrderProblem.STORED_RULES_OFF,
        OrderProblem.NOTHING_ENABLED,
    }


def test_quotes_identifiers_per_dialect() -> None:
    assert Dialect.MY_SQL.quote("t") == "`t`"
    assert Dialect.POSTGRE_SQL.quote("t") == '"t"'
    assert Dialect.SQLITE.quote("t") == '"t"'


def test_builds_an_upsert_per_dialect() -> None:
    assert (
        Dialect.MY_SQL.upsert("`t`", ["a", "b"], ["a"], ["b"])
        == "INSERT INTO `t` (a, b) VALUES (?, ?) ON DUPLICATE KEY UPDATE b = VALUES(b)"
    )
    assert (
        Dialect.POSTGRE_SQL.upsert('"t"', ["a", "b"], ["a"], ["b"])
        == 'INSERT INTO "t" (a, b) VALUES (?, ?) ON CONFLICT (a) DO UPDATE SET b = excluded.b'
    )


def test_finds_the_dialect_of_a_db_api_connection() -> None:
    connection = sqlite3.connect(":memory:")
    try:
        assert Dialect.of(connection) is Dialect.SQLITE
    finally:
        connection.close()

    psycopg = type("Connection", (), {"__module__": "psycopg.connection"})
    pymysql = type("Connection", (), {"__module__": "pymysql.connections"})

    assert Dialect.of(psycopg()) is Dialect.POSTGRE_SQL
    assert Dialect.of(pymysql()) is Dialect.MY_SQL

    with pytest.raises(
        ValueError, match=re.escape('The "builtins" DB-API driver is not supported')
    ):
        Dialect.of(object())


def test_names_the_alert_a_ban_event_calls_for() -> None:
    now = datetime(2026, 12, 1, tzinfo=UTC)
    later = now + timedelta(hours=1)

    def banned(rule: Rule, manual: bool = False) -> AlertKind:
        return AlertKind.from_event(IpBanned(rule, manual))

    assert (
        AlertKind.from_event(BanEscalated(Visitor("192.0.2.1"), Reason.SECONDLY_LIMIT, 10, now))
        is AlertKind.BAN_ESCALATED
    )
    assert banned(Rule.deny("192.0.2.1", Reason.MANUAL_BAN, now), True) is AlertKind.MANUAL_BAN
    assert (
        banned(Rule.temporary_deny("192.0.2.1", Reason.SECONDLY_LIMIT, now, later))
        is AlertKind.TEMPORARY_BAN
    )
    assert banned(Rule.deny("192.0.2.1", Reason.HONEYPOT, now)) is AlertKind.HONEYPOT_BAN
    assert banned(Rule.deny("192.0.2.1", Reason.SCAN_PROBE, now)) is AlertKind.PROBE_BAN
    assert banned(Rule.deny("192.0.2.1", Reason.CUSTOM_RULE, now)) is AlertKind.STAGE_BAN


# The values, which are stored and sent, are the PHP ones.
PHP_VALUES: dict[type[StrEnum], list[str]] = {
    AccessAction: ["view", "create", "update", "delete", "export", "sync", "test"],
    AccessResource: [
        "dashboard", "rules", "logs", "edge", "edge_credentials", "settings", "components",
        "users", "api_keys", "audit", "approvals", "system",
    ],
    Action: ["allow", "deny", "challenge", "queue"],
    AlertKind: [
        "ban_escalated", "temporary_ban", "manual_ban", "honeypot_ban", "probe_ban", "stage_ban",
    ],
    AwsWafScope: ["REGIONAL", "CLOUDFRONT"],
    AzureMatchVariable: ["SocketAddr", "RemoteAddr"],
    AzureWafPolicyType: ["front_door", "application_gateway"],
    ChallengeOutcome: ["passed", "failed", "denied"],
    ComponentAction: ["allow", "deny", "challenge"],
    ComponentMatch: ["all", "any"],
    ConditionField: ["path", "method", "header", "user_agent", "ip"],
    ConditionOperator: ["equals", "prefix", "glob", "contains", "present", "in_range"],
    Dialect: ["mysql", "pgsql", "sqlite"],
    EdgeExclusion: ["reserved", "never_block", "allowed", "trusted_bot", "unsupported"],
    FindingSeverity: ["error", "warning"],
    IpFamily: ["ipv4", "ipv6"],
    LogoFormat: ["png", "jpeg", "webp", "svg"],
    LogoProblem: ["too_large", "unsupported", "unsafe_svg"],
    OrderProblem: [
        "allow_after_filter", "custom_allow_after_filter", "manual_rules_shadowed",
        "bans_skipped", "custom_bans_skipped", "allow_list_shadowed", "bans_over_allow_list",
        "custom_allow_before_ip", "crawlers_blocked", "ban_before_allow", "deny_after_filter",
        "costly_before_cheap", "session_limit_unguarded", "stored_rules_off", "nothing_enabled",
    ],
    Reason: [
        "ip_allowed", "trusted_bot", "ip_denied", "user_agent_denied", "header_denied",
        "rdns_denied", "fake_trusted_bot", "manual_ban", "honeypot", "scan_probe",
        "secondly_limit", "minutely_limit", "hourly_limit", "daily_limit", "missing_js_cookie",
        "missing_referer", "too_many_sessions", "online_limit_reached", "custom_rule",
    ],
    # The panel's languages: Shieldon\Laravel\Enums\Locale.
    PanelLocale: [
        "en", "zh_TW", "zh_CN", "ja", "ko", "fr", "de", "es", "pt_BR", "it", "ru", "tr", "vi",
        "id", "ar",
    ],
    Role: ["owner", "admin", "operator", "viewer"],
    RuleType: ["allow", "deny", "temporary_deny"],
    SettingType: [
        "bool", "int", "nullable_int", "string", "nullable_string", "strings", "ip_ranges",
        "names", "secret",
    ],
    StageCost: ["memory", "database", "counters", "dns"],
    StageKind: ["rule", "filter", "custom"],
    StageSource: ["builtin", "app", "panel"],
    TrialOutcome: ["off", "skipped", "passed", "decided", "not_reached"],
    TrustedEdge: ["cloudflare", "aws", "google", "azure"],
    # The panel's audit log: Shieldon\Laravel\Enums\AuditEvent, AuditActorType.
    AuditEvent: [
        "session.login", "session.login_failed", "session.two_factor_failed", "session.confirm",
        "session.confirm_failed", "session.logout", "account.password",
        "account.two_factor_enabled", "account.two_factor_setup_failed",
        "account.two_factor_disabled", "account.recovery_codes", "users.create", "users.update",
        "users.password", "users.two_factor_reset", "users.delete", "users.two_factor_policy",
        "api_keys.create", "api_keys.delete", "api_keys.refused", "approvals.request",
        "approvals.approve", "approvals.reject", "approvals.approve_failed", "rules.create",
        "rules.update", "rules.delete", "rules.ban_refused", "components.create",
        "components.update", "components.delete", "components.arrange", "components.reset",
        "settings.update", "settings.logo_update", "settings.logo_delete",
        "edge_credentials.update", "edge.sync", "edge.blocklist_add", "edge.blocklist_remove",
        "edge.ranges_add", "edge.ranges_remove", "edge.ranges_reset", "edge.ranges_refresh",
    ],
    AuditActorType: ["account", "app_user", "api_key", "console", "guest"],
    TwoFactorMethod: ["totp", "recovery_code"],
    # The configuration's drivers: strings in PHP's config/shieldon.php, the
    # same values in the three ports.
    DatabaseDriver: ["memory", "sqlite", "mysql", "pgsql"],
    StoreDriver: ["database", "cache", "memory"],
    HealthStatus: ["ok", "warn", "fail", "skip"],
    StorageStatus: [
        "shared", "single_server", "per_request", "uncached", "database", "custom", "unknown",
        "undefined",
    ],
}  # fmt: skip


@pytest.mark.parametrize("enum", list(PHP_VALUES), ids=lambda e: e.__name__)
def test_keeps_the_php_values_in_the_php_order(enum: type[StrEnum]) -> None:
    assert [case.value for case in enum] == PHP_VALUES[enum]


def test_covers_every_enum_of_the_package() -> None:
    names = {path.stem for path in ENUMS.glob("*.py")} - {"__init__"}

    assert len(PHP_VALUES) == len(names) == 36


def test_keeps_the_php_values_so_stored_data_reads_back() -> None:
    assert Reason("ip_allowed") is Reason.IP_ALLOWED
    assert Dialect("pgsql") is Dialect.POSTGRE_SQL
    assert AlertKind("ban_escalated") is AlertKind.BAN_ESCALATED
    assert f"{Reason.SCAN_PROBE}" == "scan_probe"


def test_names_the_resource_of_an_audit_event() -> None:
    assert AuditEvent.LOGIN.resource() == "session"
    assert AuditEvent.CREDENTIALS_UPDATED.resource() == "edge_credentials"
