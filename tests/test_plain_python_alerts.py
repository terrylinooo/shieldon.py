"""PlainPhpAlertsTest.php: the alerts without a framework, wired as the docs show them.

Only the HTTP client, the database (an in-memory SQLite connection) and the
clock differ.
"""

import json
import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass

import pytest
from tests.fakes.fake_http_client import FakeHttpClient

from shieldon.actions.ban_ip import BanIp
from shieldon.alerts.alert_channels import AlertChannels
from shieldon.alerts.alert_composer import AlertComposer
from shieldon.alerts.alert_throttle import AlertThrottle
from shieldon.alerts.send_ban_alerts import SendBanAlerts
from shieldon.alerts.urllib_webhook_poster import UrllibWebhookPoster
from shieldon.clock.frozen_clock import FrozenClock
from shieldon.dispatch.event_dispatcher import EventDispatcher
from shieldon.enums.alert_kind import AlertKind
from shieldon.firewall import Firewall
from shieldon.http.visitor_factory import VisitorFactory
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.rules.temporary_bans import TemporaryBans
from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_counter_store import SqlCounterStore
from shieldon.storage.sql.sql_rule_repository import SqlRuleRepository
from shieldon.storage.sql.sql_schema import SqlSchema


@dataclass
class Setup:
    clock: FrozenClock
    rules: SqlRuleRepository
    http: FakeHttpClient
    alerts: SendBanAlerts
    events: EventDispatcher
    firewall: Firewall


@pytest.fixture
def setup() -> Iterator[Setup]:
    clock = FrozenClock(1_700_000_400)
    connection = sqlite3.connect(":memory:")
    db = Database(connection)
    SqlSchema(db).create()

    rules = SqlRuleRepository(db, clock)
    counters = SqlCounterStore(db, clock)

    http = FakeHttpClient()
    webhooks = UrllibWebhookPoster(http)

    alerts = SendBanAlerts.throttled(
        AlertChannels.from_settings(
            webhooks,
            {
                "slack_webhook_url": None,
                "discord_webhook_url": "",
                "telegram_bot_token": "123456:ABC-DEF",
                "telegram_chat_id": "-1001234567890",
            },
        ),
        AlertThrottle(counters, clock, window=600),
        AlertComposer("example.com", "UTC"),
        kinds=[AlertKind.BAN_ESCALATED, AlertKind.TEMPORARY_BAN, AlertKind.MANUAL_BAN],
    )

    events = EventDispatcher(alerts.listeners())

    firewall = Firewall(
        InspectionPipeline(
            [RuleListRule(rules, clock), FrequencyFilter(counters, clock, per_second=2)]
        ),
        events,
        TemporaryBans(rules, clock, seconds=3600),
        clock,
    )

    yield Setup(clock, rules, http, alerts, events, firewall)
    connection.close()


def banned_texts(http: FakeHttpClient) -> list[str]:
    return [str(json.loads(request.body)["text"]).split("\n")[0] for request in http.requests]


def test_alerts_once_per_window_about_the_bans_the_firewall_stores_then_sums_up_the_rest(
    setup: Setup,
) -> None:
    factory = VisitorFactory()

    for ip in ["192.0.2.1", "192.0.2.2", "192.0.2.3"]:
        visitor = factory.from_server_params({"REMOTE_ADDR": ip})

        for _ in range(3):
            setup.firewall.inspect(visitor)

    BanIp(setup.rules, setup.clock, setup.events)("198.51.100.7")

    setup.clock.advance(600)
    setup.alerts.flush()

    assert banned_texts(setup.http) == [
        "example.com: 192.0.2.1 is banned for a while",
        "example.com: 198.51.100.7 was banned by an administrator",
        "example.com: 2 more temporary bans during this period",
    ]
