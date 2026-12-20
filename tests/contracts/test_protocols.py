"""The contracts are Protocols, and the fakes and implementations of this stage meet them."""

import sqlite3
from collections.abc import Sequence
from typing import Protocol

import pytest
from tests.fakes import fake_aws_waf, fake_azure, fake_cloudflare, fake_google_cloud
from tests.fakes.array_cache import ArrayCache
from tests.fakes.fake_aws_waf import FakeAwsWaf
from tests.fakes.fake_azure import FakeAzure
from tests.fakes.fake_captcha import FakeCaptcha
from tests.fakes.fake_cloudflare import FakeCloudflare
from tests.fakes.fake_edge import FakeEdge
from tests.fakes.fake_form_poster import FakeFormPoster
from tests.fakes.fake_google_cloud import FakeGoogleCloud
from tests.fakes.fake_http_client import FakeHttpClient
from tests.fakes.fake_resolver import FakeResolver
from tests.fakes.read_counting_rules import ReadCountingRules
from tests.fakes.recording_dispatcher import RecordingDispatcher
from tests.fakes.recording_sender import RecordingSender
from tests.fakes.reversing_secret_box import ReversingSecretBox
from tests.fakes.scripted_connection import ScriptedConnection
from tests.fakes.scripted_edge_http import ScriptedEdgeHttp

from shieldon.alerts.alert_composer import AlertComposer
from shieldon.alerts.discord_webhook_sender import DiscordWebhookSender
from shieldon.alerts.slack_webhook_sender import SlackWebhookSender
from shieldon.alerts.telegram_bot_sender import TelegramBotSender
from shieldon.alerts.urllib_webhook_poster import UrllibWebhookPoster
from shieldon.captcha.captcha_interface import CaptchaInterface
from shieldon.captcha.image_captcha import ImageCaptcha
from shieldon.captcha.proof_of_work_captcha import ProofOfWorkCaptcha
from shieldon.captcha.re_captcha import ReCaptcha
from shieldon.captcha.re_captcha_v3 import ReCaptchaV3
from shieldon.captcha.slider_captcha import SliderCaptcha
from shieldon.captcha.turnstile import Turnstile
from shieldon.captcha.urllib_form_poster import UrllibFormPoster
from shieldon.clock.frozen_clock import FrozenClock
from shieldon.clock.system_clock import SystemClock
from shieldon.contracts.alert_sender import AlertSender
from shieldon.contracts.alert_writer import AlertWriter
from shieldon.contracts.app_routes import AppRoutes
from shieldon.contracts.cache import Cache
from shieldon.contracts.clock import Clock
from shieldon.contracts.component_repository import ComponentRepository
from shieldon.contracts.counter_store import CounterStore
from shieldon.contracts.edge_blocklist import EdgeBlocklist
from shieldon.contracts.edge_http import EdgeHttp
from shieldon.contracts.edge_state_repository import EdgeStateRepository
from shieldon.contracts.event_dispatcher import EventDispatcherInterface, StoppableEventInterface
from shieldon.contracts.form_poster import FormPoster
from shieldon.contracts.hostname_resolver import HostnameResolver
from shieldon.contracts.http_client import HttpClient
from shieldon.contracts.log_repository import LogRepository
from shieldon.contracts.rule_repository import RuleRepository
from shieldon.contracts.secret_box import SecretBox
from shieldon.contracts.settings_repository import SettingsRepository
from shieldon.contracts.sql_connection import SqlConnection, SqlCursor
from shieldon.contracts.webhook_poster import WebhookPoster
from shieldon.dispatch.event_dispatcher import EventDispatcher
from shieldon.dns.cached_resolver import CachedResolver
from shieldon.dns.system_resolver import SystemResolver
from shieldon.edge.aws_waf_ip_sets import AwsWafIpSets
from shieldon.edge.azure_client_credentials import AzureClientCredentials
from shieldon.edge.azure_waf_policy import AzureWafPolicy
from shieldon.edge.cloudflare_ip_list import CloudflareIpList
from shieldon.edge.edge_response import EdgeResponse
from shieldon.edge.google_address_groups import GoogleAddressGroups
from shieldon.edge.google_service_account import GoogleServiceAccount
from shieldon.edge.urllib_edge_http import UrllibEdgeHttp
from shieldon.http_client.urllib_client import UrllibClient
from shieldon.storage.cache.cache_counter_store import CacheCounterStore
from shieldon.storage.in_memory_counter_store import InMemoryCounterStore
from shieldon.storage.in_memory_edge_state_repository import InMemoryEdgeStateRepository
from shieldon.storage.in_memory_log_repository import InMemoryLogRepository
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository
from shieldon.storage.in_memory_settings_repository import InMemorySettingsRepository
from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_counter_store import SqlCounterStore
from shieldon.storage.sql.sql_edge_state_repository import SqlEdgeStateRepository
from shieldon.storage.sql.sql_log_repository import SqlLogRepository
from shieldon.storage.sql.sql_rule_repository import SqlRuleRepository
from shieldon.storage.sql.sql_settings_repository import SqlSettingsRepository

CONTRACTS: list[type] = [
    AlertSender,
    AlertWriter,
    AppRoutes,
    Cache,
    Clock,
    ComponentRepository,
    CounterStore,
    EdgeBlocklist,
    EdgeHttp,
    EdgeStateRepository,
    EventDispatcherInterface,
    StoppableEventInterface,
    FormPoster,
    HostnameResolver,
    HttpClient,
    LogRepository,
    RuleRepository,
    SecretBox,
    SettingsRepository,
    SqlConnection,
    SqlCursor,
    WebhookPoster,
]


# CaptchaInterface lives in captcha/, as in PHP, and is a Protocol too.
@pytest.mark.parametrize("contract", [*CONTRACTS, CaptchaInterface], ids=lambda c: c.__name__)
def test_contracts_are_protocols(contract: type) -> None:
    assert Protocol in contract.__bases__


def test_the_implementations_meet_their_contracts() -> None:
    # mypy checks these assignments; at run time they only have to build.
    clocks: list[Clock] = [FrozenClock(), SystemClock()]
    caches: list[Cache] = [ArrayCache()]
    resolvers: list[HostnameResolver] = [
        FakeResolver(),
        SystemResolver(),
        CachedResolver(FakeResolver(), ArrayCache()),
    ]
    dispatchers: list[EventDispatcherInterface] = [EventDispatcher(), RecordingDispatcher()]
    boxes: list[SecretBox] = [ReversingSecretBox()]

    assert len(clocks) + len(caches) + len(resolvers) + len(dispatchers) + len(boxes) == 9


def test_the_stores_meet_their_contracts() -> None:
    # mypy checks these assignments; at run time they only have to build.
    scripted = ScriptedConnection()
    native = sqlite3.connect(":memory:")
    connections: list[SqlConnection] = [native, scripted]
    cursors: list[SqlCursor] = [native.cursor(), scripted.cursor()]
    db = Database(native)
    counters: list[CounterStore] = [
        InMemoryCounterStore(),
        CacheCounterStore(ArrayCache()),
        SqlCounterStore(db),
    ]
    rules: list[RuleRepository] = [InMemoryRuleRepository(), SqlRuleRepository(db)]
    logs: list[LogRepository] = [InMemoryLogRepository(), SqlLogRepository(db)]
    settings: list[SettingsRepository] = [InMemorySettingsRepository(), SqlSettingsRepository(db)]
    edge_states: list[EdgeStateRepository] = [
        InMemoryEdgeStateRepository(),
        SqlEdgeStateRepository(db),
    ]
    native.close()

    built: list[Sequence[object]] = [
        connections,
        cursors,
        counters,
        rules,
        logs,
        settings,
        edge_states,
    ]
    assert [len(kind) for kind in built] == [2, 2, 3, 2, 2, 2, 2]


def test_the_captchas_and_http_clients_meet_their_contracts() -> None:
    # mypy checks these assignments; at run time they only have to build.
    secret = "s" * 32
    clock = FrozenClock()
    counters = InMemoryCounterStore(clock)
    clients: list[HttpClient] = [UrllibClient(), FakeHttpClient()]
    posters: list[FormPoster] = [UrllibFormPoster(UrllibClient()), FakeFormPoster()]
    captchas: list[CaptchaInterface] = [
        FakeCaptcha(),
        ImageCaptcha(secret, counters, clock),
        ProofOfWorkCaptcha(secret, counters, clock),
        SliderCaptcha(secret, counters, clock),
        ReCaptcha(FakeFormPoster(), "site", "secret"),
        ReCaptchaV3(FakeFormPoster(), "site", "secret"),
        Turnstile(FakeFormPoster(), "site", "secret"),
    ]

    assert [len(kind) for kind in (clients, posters, captchas)] == [2, 2, 7]


def test_the_alert_senders_writers_and_posters_meet_their_contracts() -> None:
    # mypy checks these assignments; at run time they only have to build.
    poster = UrllibWebhookPoster(FakeHttpClient())
    posters: list[WebhookPoster] = [poster, UrllibWebhookPoster()]
    senders: list[AlertSender] = [
        RecordingSender(),
        SlackWebhookSender(poster, "https://hooks.slack.com/services/T0/B0/x"),
        DiscordWebhookSender(poster, "https://discord.com/api/webhooks/1/x"),
        TelegramBotSender(poster, "1:x", "-1"),
    ]
    writers: list[AlertWriter] = [AlertComposer()]

    assert [len(kind) for kind in (posters, senders, writers)] == [2, 4, 1]


def test_the_edge_drivers_and_edge_http_meet_their_contracts() -> None:
    # mypy checks these assignments; at run time they only have to build.
    https: list[EdgeHttp] = [
        UrllibEdgeHttp(FakeHttpClient()),
        UrllibEdgeHttp(),
        ScriptedEdgeHttp(lambda method, url: EdgeResponse(200)),
        FakeCloudflare(),
        FakeAwsWaf(),
        FakeGoogleCloud(),
        FakeAzure(),
    ]
    http = https[0]
    edges: list[EdgeBlocklist] = [
        FakeEdge(),
        CloudflareIpList(http, fake_cloudflare.ACCOUNT, fake_cloudflare.LIST, "token"),
        AwsWafIpSets(
            http,
            fake_aws_waf.KEY,
            fake_aws_waf.SECRET,
            "us-east-1",
            ipv4_set_name="a",
            ipv4_set_id=fake_aws_waf.V4_ID,
        ),
        GoogleAddressGroups(
            http,
            GoogleServiceAccount(fake_google_cloud.service_account_key()),
            "shieldon-v4",
        ),
        AzureWafPolicy(
            http,
            AzureClientCredentials(fake_azure.TENANT, fake_azure.CLIENT, fake_azure.SECRET),
            fake_azure.SUBSCRIPTION,
            "rg",
            "p",
        ),
    ]
    rules: RuleRepository = ReadCountingRules(InMemoryRuleRepository())

    assert [len(kind) for kind in (https, edges)] == [7, 5]
    assert rules.count() == 0
