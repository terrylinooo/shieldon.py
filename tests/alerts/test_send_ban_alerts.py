"""SendBanAlertsTest.php.

PHP's error log is the ``shieldon.alerts`` logger here, read with ``caplog``.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, cast

import pytest
from tests.fakes.recording_sender import RecordingSender

from shieldon.alerts.alert import Alert
from shieldon.alerts.alert_channels import AlertChannels
from shieldon.alerts.alert_composer import AlertComposer
from shieldon.alerts.alert_failed import AlertFailed
from shieldon.alerts.alert_log import AlertLog
from shieldon.alerts.alert_throttle import AlertThrottle
from shieldon.alerts.discord_webhook_sender import DiscordWebhookSender
from shieldon.alerts.invalid_alert_setting import InvalidAlertSetting
from shieldon.alerts.send_ban_alerts import SendBanAlerts
from shieldon.alerts.slack_webhook_sender import SlackWebhookSender
from shieldon.alerts.suppressed import Suppressed
from shieldon.alerts.telegram_bot_sender import TelegramBotSender
from shieldon.clock.frozen_clock import FrozenClock
from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.alert_sender import AlertSender
from shieldon.contracts.alert_writer import AlertWriter
from shieldon.contracts.counter_store import CounterStore
from shieldon.enums.alert_kind import AlertKind
from shieldon.enums.reason import Reason
from shieldon.events.ban_escalated import BanEscalated
from shieldon.events.ip_banned import IpBanned
from shieldon.events.ip_unbanned import IpUnbanned
from shieldon.inspection.visitor import Visitor
from shieldon.rules.rule import Rule
from shieldon.storage.in_memory_counter_store import InMemoryCounterStore

LOGGER = "shieldon.alerts"
WINDOW = 1_700_000_400 // 600


def escalated(ip: str = "192.0.2.1") -> BanEscalated:
    return BanEscalated(Visitor(ip), Reason.SECONDLY_LIMIT, 10, Timestamp.at(1_700_000_000))


def manual_ban(ip: str = "192.0.2.9") -> IpBanned:
    return IpBanned(Rule.deny(ip, Reason.MANUAL_BAN, Timestamp.at(1_700_000_000)), manual=True)


@dataclass
class Context:
    clock: FrozenClock = field(default_factory=lambda: FrozenClock(1_700_000_400))
    sender: RecordingSender = field(default_factory=RecordingSender)
    failures: list[tuple[str, str]] = field(default_factory=list)

    def report(self, e: Exception, channel: str) -> None:
        self.failures.append((channel, str(e)))


@pytest.fixture
def ctx() -> Context:
    return Context()


@pytest.fixture
def error_log(caplog: pytest.LogCaptureFixture) -> Callable[[], str]:
    caplog.set_level("ERROR", LOGGER)

    return lambda: "\n".join(r.getMessage() for r in caplog.records if r.name == LOGGER)


def test_sends_an_alert_for_the_kinds_it_is_told_to_permanent_bans_by_default(ctx: Context) -> None:
    alerts = SendBanAlerts.unthrottled(AlertChannels({"test": ctx.sender}))

    alerts(escalated())
    alerts(manual_ban())
    alerts(IpUnbanned(manual_ban().rule))

    assert ctx.sender.subjects() == ["Shieldon: 192.0.2.1 is now banned for good"]


def test_sends_every_alert_without_a_throttle(ctx: Context) -> None:
    alerts = SendBanAlerts.unthrottled(
        AlertChannels({"test": ctx.sender}), kinds=[AlertKind.BAN_ESCALATED, AlertKind.MANUAL_BAN]
    )

    alerts(escalated("192.0.2.1"))
    alerts(escalated("192.0.2.2"))
    alerts(manual_ban())
    alerts.flush()

    assert len(ctx.sender.alerts) == 3


def test_holds_back_repeats_and_sends_the_summary_with_the_next_windows_first_alert(
    ctx: Context,
) -> None:
    alerts = SendBanAlerts.throttled(
        AlertChannels({"test": ctx.sender}),
        AlertThrottle(InMemoryCounterStore(ctx.clock), ctx.clock),
    )

    for i in range(1, 6):
        alerts(escalated(f"192.0.2.{i}"))

    ctx.clock.advance(600)
    alerts(escalated("192.0.2.99"))

    assert ctx.sender.subjects() == [
        "Shieldon: 192.0.2.1 is now banned for good",
        "Shieldon: 4 more bans made permanent during this period",
        "Shieldon: 192.0.2.99 is now banned for good",
    ]


def test_sends_a_due_summary_when_flushed(ctx: Context) -> None:
    alerts = SendBanAlerts.throttled(
        AlertChannels({"test": ctx.sender}),
        AlertThrottle(InMemoryCounterStore(ctx.clock), ctx.clock),
    )

    alerts(escalated("192.0.2.1"))
    alerts(escalated("192.0.2.2"))
    alerts.flush()
    ctx.clock.advance(600)
    alerts.flush()
    alerts.flush()

    assert ctx.sender.subjects() == [
        "Shieldon: 192.0.2.1 is now banned for good",
        "Shieldon: 1 more ban made permanent during this period",
    ]


def test_keeps_sending_to_the_other_channels_when_one_fails_and_reports_the_failure(
    ctx: Context,
) -> None:
    alerts = SendBanAlerts.unthrottled(
        AlertChannels(
            {"slack": RecordingSender(AlertFailed.status("Slack", 500)), "test": ctx.sender}
        ),
        report=ctx.report,
    )

    alerts(escalated())

    assert len(ctx.sender.alerts) == 1
    assert ctx.failures == [("slack", "Slack answered with HTTP 500.")]


class _BrokenStore:
    def increment(self, key: str, ttl: int) -> int:
        msg = "store down"
        raise RuntimeError(msg)

    def get(self, key: str) -> int:
        msg = "store down"
        raise RuntimeError(msg)

    def forget(self, key: str) -> None:
        pass

    def touch(self, pool: str, member: str, ttl: int) -> int:
        return 1

    def forget_pool(self, pool: str) -> None:
        pass


def test_sends_nothing_and_reports_when_the_throttles_store_fails(ctx: Context) -> None:
    store: CounterStore = _BrokenStore()
    alerts = SendBanAlerts.throttled(
        AlertChannels({"test": ctx.sender}), AlertThrottle(store, ctx.clock), report=ctx.report
    )

    alerts(escalated())
    alerts.flush()

    assert ctx.sender.alerts == []
    assert ctx.failures == [("@throttle", "store down"), ("@throttle", "store down")]


def test_writes_failures_to_the_php_error_log_without_a_reporter(
    error_log: Callable[[], str],
) -> None:
    SendBanAlerts.unthrottled(
        AlertChannels({"slack": RecordingSender(AlertFailed.unreachable("Slack"))})
    )(escalated())

    assert (
        "Shieldon could not send an alert through slack: Slack could not be reached." in error_log()
    )


def test_logs_a_reporter_that_throws_instead_of_throwing_into_the_request(
    ctx: Context, error_log: Callable[[], str]
) -> None:
    def throwing(e: Exception, channel: str) -> None:
        msg = "reporter broken: secret"
        raise RuntimeError(msg)

    alerts = SendBanAlerts.throttled(
        AlertChannels({"slack": RecordingSender(AlertFailed.status("Slack", 500))}),
        AlertThrottle(InMemoryCounterStore(ctx.clock), ctx.clock),
        report=throwing,
    )

    alerts(escalated("192.0.2.1"))
    alerts(escalated("192.0.2.2"))
    ctx.clock.advance(600)
    alerts.flush()

    log = error_log()

    assert (
        log.count(
            "Shieldon could not send an alert through slack, and the report closure failed too."
        )
        == 2
    )
    assert "secret" not in log


class _UntranslatedWriter:
    def for_ban(self, event: IpBanned | BanEscalated) -> Alert:
        msg = "no translation"
        raise RuntimeError(msg)

    def summary(self, suppressed: Suppressed) -> Alert:
        return Alert(suppressed.kind, f"{suppressed.count} more", "")

    def test(self, now: datetime) -> Alert:
        return Alert(None, "test", "")


def test_reports_a_writer_that_throws_and_sends_nothing_for_it(ctx: Context) -> None:
    writer: AlertWriter = _UntranslatedWriter()
    alerts = SendBanAlerts.unthrottled(
        AlertChannels({"test": ctx.sender}), writer, report=ctx.report
    )

    alerts(escalated())

    assert ctx.sender.alerts == []
    assert ctx.failures == [("@writer", "no translation")]
    assert writer.test(Timestamp.at(0)).subject == "test"


def test_uses_the_composer_it_is_given(ctx: Context) -> None:
    SendBanAlerts.unthrottled(AlertChannels({"test": ctx.sender}), AlertComposer("example.com"))(
        escalated()
    )

    assert ctx.sender.subjects() == ["example.com: 192.0.2.1 is now banned for good"]


def test_lists_itself_for_the_events_it_handles() -> None:
    alerts = SendBanAlerts.unthrottled(AlertChannels({}))

    assert alerts.listeners() == {IpBanned: [alerts], BanEscalated: [alerts]}


def test_reports_how_each_channel_went(ctx: Context) -> None:
    failure = RuntimeError("custom channel down")
    channels = AlertChannels({"ok": ctx.sender, "broken": RecordingSender(failure)})

    assert channels.names() == ["ok", "broken"]
    assert channels.send(AlertComposer().test(Timestamp.at(0))) == {"ok": None, "broken": failure}


def test_does_nothing_and_touches_no_store_without_channels(ctx: Context) -> None:
    counters = InMemoryCounterStore(ctx.clock)
    alerts = SendBanAlerts.throttled(AlertChannels.build({}), AlertThrottle(counters, ctx.clock))

    alerts(escalated())
    alerts.flush()

    assert counters.get(f"shieldon:alert:default:ban_escalated:600:{WINDOW}") == 0


def test_sends_one_summary_of_every_late_window_then_the_alert_per_ban(ctx: Context) -> None:
    counters = InMemoryCounterStore(ctx.clock)
    alerts = SendBanAlerts.throttled(
        AlertChannels({"test": ctx.sender}), AlertThrottle(counters, ctx.clock)
    )

    alerts(escalated("192.0.2.1"))
    alerts(escalated("192.0.2.2"))
    ctx.clock.advance(600)
    counters.increment(f"shieldon:alert:default:ban_escalated:600:{WINDOW + 1}", 4200)
    counters.increment(f"shieldon:alert:default:ban_escalated:600:{WINDOW + 1}", 4200)
    ctx.clock.advance(600)
    alerts(escalated("192.0.2.3"))

    assert ctx.sender.subjects() == [
        "Shieldon: 192.0.2.1 is now banned for good",
        "Shieldon: 2 more bans made permanent during this period",
        "Shieldon: 192.0.2.3 is now banned for good",
    ]


def test_names_its_throttle_and_its_intent(ctx: Context) -> None:
    unthrottled = SendBanAlerts.unthrottled(
        AlertChannels({"test": ctx.sender}), kinds=[AlertKind.MANUAL_BAN]
    )

    unthrottled(manual_ban())
    unthrottled(manual_ban())
    unthrottled(escalated())

    assert ctx.sender.subjects() == [
        "Shieldon: 192.0.2.9 was banned by an administrator",
        "Shieldon: 192.0.2.9 was banned by an administrator",
    ]


def test_logs_only_the_class_of_an_exception_core_does_not_vouch_for(
    error_log: Callable[[], str],
) -> None:
    leaky = RuntimeError("cURL error 28 for https://hooks.slack.com/services/T0/B0/secret")
    # PHP's anonymous classes have no name; a class named "" stands for one.
    anonymous = type("", (RuntimeError,), {})("https://api.telegram.org/bot123:secret/sendMessage")

    SendBanAlerts.unthrottled(
        AlertChannels({"custom": RecordingSender(leaky), "other": RecordingSender(anonymous)})
    )(escalated())

    log = error_log()

    assert "Shieldon could not send an alert through custom: RuntimeError" in log
    assert "Shieldon could not send an alert through other: an exception" in log
    assert "secret" not in log
    assert "hooks.slack.com" not in log


class _CountingPoster:
    def __init__(self) -> None:
        self.channels: list[str] = []
        self.posts: list[tuple[str, str]] = []

    def post(self, channel: str, url: str, payload: Mapping[str, object]) -> None:
        self.channels.append(channel)
        self.posts.append((channel, url))


def test_builds_the_channels_it_can_and_leaves_out_a_malformed_one_without_throwing(
    ctx: Context, error_log: Callable[[], str]
) -> None:
    poster = _CountingPoster()
    factories: dict[str, Callable[[], AlertSender]] = {
        "slack": lambda: SlackWebhookSender(
            poster, "https://hooks.slack.com/services/T0/B0/secret"
        ),
        "telegram": lambda: TelegramBotSender(poster, "123456secret", "-1001"),
        "discord": lambda: DiscordWebhookSender(
            poster, "https://discord.com/api/webhooks/1/secret"
        ),
    }

    channels = AlertChannels.build(factories)
    SendBanAlerts.unthrottled(channels)(escalated())

    assert channels.names() == ["slack", "discord"]
    assert poster.channels == ["Slack", "Discord"]
    assert (
        'Shieldon could not set up the alert channel "telegram":'
        ' The Telegram bot token must look like "123456:ABC-DEF...".'
    ) in error_log()
    assert "secret" not in error_log()

    AlertChannels.build(factories, ctx.report)

    assert ctx.failures == [
        ("telegram", 'The Telegram bot token must look like "123456:ABC-DEF...".')
    ]


def test_logs_a_setup_failure_whose_report_closure_throws(error_log: Callable[[], str]) -> None:
    def throw(*_: object) -> AlertSender:
        msg = "secret"
        raise RuntimeError(msg)

    AlertChannels.build({"custom": throw}, throw)

    assert (
        'Shieldon could not set up the alert channel "custom", and the report closure failed too.'
        in error_log()
    )
    assert "secret" not in error_log()


@pytest.mark.parametrize(
    "senders",
    [
        pytest.param({"": RecordingSender()}, id="empty"),
        pytest.param({"@throttle": RecordingSender()}, id="reserved"),
        pytest.param({0: RecordingSender()}, id="a list"),
        pytest.param({"123": RecordingSender()}, id="a numeric name"),
        # Python-only: what PHP keys by an integer, at the edges.
        pytest.param({"-5": RecordingSender()}, id="a negative number"),
        pytest.param({"9223372036854775807": RecordingSender()}, id="PHP_INT_MAX"),
        pytest.param({"-9223372036854775808": RecordingSender()}, id="PHP_INT_MIN"),
    ],
)
def test_refuses_a_channel_name_that_is_empty_a_number_or_reserved(senders: dict[Any, Any]) -> None:
    with pytest.raises(
        InvalidAlertSetting,
        match=r"^An alert channel's name must not be empty, a number or start with \"@\"",
    ) as caught:
        AlertChannels(cast("Mapping[str, AlertSender]", senders))

    assert caught.value.key is None


@pytest.mark.parametrize(
    "name", ["0123", "-0", "+5", "1.5", "9223372036854775808", "-9223372036854775809", " 5"]
)
def test_takes_a_name_php_keeps_as_a_string(name: str) -> None:
    # Python-only: PHP keys these by the string, so they are names.
    assert AlertChannels({name: RecordingSender()}).names() == [name]


def test_leaves_out_a_channel_with_a_numeric_name_when_it_builds_them_and_reports_it(
    ctx: Context,
) -> None:
    channels = AlertChannels.build({"5": RecordingSender}, ctx.report)

    assert channels.is_empty()
    assert ctx.failures[0][0] == "5"
    assert ctx.failures[0][1].startswith(
        'An alert channel\'s name must not be empty, a number or start with "@"'
    )


def test_leaves_out_a_channel_with_a_reserved_name_when_it_builds_them_and_reports_it(
    ctx: Context,
) -> None:
    built = False

    def reserved() -> RecordingSender:
        nonlocal built
        built = True
        return RecordingSender()

    channels = AlertChannels.build({"@writer": reserved, "test": lambda: ctx.sender}, ctx.report)

    assert channels.names() == ["test"]
    assert not built
    assert ctx.failures[0][0] == "@writer"
    assert ctx.failures[0][1].startswith(
        'An alert channel\'s name must not be empty, a number or start with "@"'
    )


@pytest.mark.parametrize(
    ("settings", "names", "failures"),
    [
        pytest.param({}, [], [], id="nothing"),
        pytest.param(
            {
                "slack_webhook_url": "",
                "discord_webhook_url": None,
                "telegram_bot_token": " ",
                "telegram_chat_id": "",
            },
            [],
            [],
            id="empty and null values",
        ),
        pytest.param(
            {
                "slack_webhook_url": "https://hooks.slack.com/services/T0/B0/secret",
                "discord_webhook_url": " https://discord.com/api/webhooks/1/secret ",
                "telegram_bot_token": "123456:secret",
                "telegram_chat_id": "-1001",
                "mail_to": "ignored@example.com",
            },
            ["slack", "discord", "telegram"],
            [],
            id="every channel",
        ),
        pytest.param(
            {
                "slack_webhook_url": "http://hooks.slack.com/secret",
                "discord_webhook_url": "https://discord.com/api/webhooks/1/secret",
            },
            ["discord"],
            [("slack", "The Slack webhook URL must be an https URL.")],
            id="a malformed URL",
        ),
        pytest.param(
            {"telegram_bot_token": "123456:secret"},
            [],
            [
                (
                    "telegram",
                    "The Telegram channel needs both telegram_bot_token and telegram_chat_id.",
                )
            ],
            id="telegram without its chat",
        ),
        pytest.param(
            {"telegram_chat_id": "-1001", "telegram_api_base": "https://tg.example.com"},
            [],
            [
                (
                    "telegram",
                    "The Telegram channel needs both telegram_bot_token and telegram_chat_id.",
                )
            ],
            id="telegram without its token",
        ),
        pytest.param(
            {"telegram_bot_token": "secret", "telegram_chat_id": "-1001"},
            [],
            [("telegram", 'The Telegram bot token must look like "123456:ABC-DEF...".')],
            id="telegram with a malformed token",
        ),
    ],
)
def test_builds_the_configured_channels_from_settings_leaving_out_the_empty_ones_quietly_and_reporting_the_bad_ones(  # noqa: E501
    ctx: Context,
    settings: dict[str, str | None],
    names: list[str],
    failures: list[tuple[str, str]],
) -> None:
    poster = _CountingPoster()

    channels = AlertChannels.from_settings(poster, settings, ctx.report)
    channels.send(AlertComposer().test(Timestamp.at(0)))

    assert channels.names() == names
    assert [channel for channel, _ in poster.posts] == [name.capitalize() for name in names]
    assert ctx.failures == failures

    for _, message in ctx.failures:
        assert "secret" not in message


def test_posts_to_the_telegram_bot_api_server_the_settings_name() -> None:
    poster = _CountingPoster()

    AlertChannels.from_settings(
        poster,
        {
            "telegram_bot_token": "123456:ABC",
            "telegram_chat_id": "-1001",
            "telegram_api_base": "https://tg.example.com/",
        },
    ).send(AlertComposer().test(Timestamp.at(0)))

    assert poster.posts[0][1] == "https://tg.example.com/bot123456:ABC/sendMessage"


@pytest.mark.parametrize(
    ("settings", "key"),
    [
        pytest.param({"telegram_chat_id": "-1001"}, "telegram_bot_token", id="no token"),
        pytest.param({"telegram_bot_token": "123456:secret"}, "telegram_chat_id", id="no chat"),
    ],
)
def test_names_the_missing_telegram_setting(settings: dict[str, str | None], key: str) -> None:
    keys: list[str | None] = []

    def report(e: Exception, _: str) -> None:
        keys.append(e.key if isinstance(e, InvalidAlertSetting) else None)

    AlertChannels.from_settings(_CountingPoster(), settings, report)

    assert keys == [key]


def test_takes_the_kinds_by_their_values_too_once_each(ctx: Context) -> None:
    alerts = SendBanAlerts.unthrottled(
        AlertChannels({"test": ctx.sender}),
        kinds=["manual_ban", AlertKind.MANUAL_BAN, "ban_escalated"],
    )

    alerts(manual_ban())
    alerts(escalated())

    assert ctx.sender.subjects() == [
        "Shieldon: 192.0.2.9 was banned by an administrator",
        "Shieldon: 192.0.2.1 is now banned for good",
    ]


@pytest.mark.parametrize(
    ("kind", "named"),
    [
        pytest.param("manual_bans", '"manual_bans"', id="a misspelled value"),
        pytest.param(1, "int", id="a number"),
    ],
)
def test_refuses_an_unknown_kind_so_a_typo_never_silences_the_alerts(
    kind: object, named: str
) -> None:
    with pytest.raises(InvalidAlertSetting) as caught:
        SendBanAlerts.unthrottled(
            AlertChannels({}), kinds=cast("list[AlertKind | str]", [AlertKind.BAN_ESCALATED, kind])
        )

    assert caught.value.key == "kinds"
    assert str(caught.value) == (
        f"Unknown alert kind {named}; use an AlertKind or one of ban_escalated, temporary_ban,"
        " manual_ban, honeypot_ban, probe_ban, stage_ban."
    )


def test_names_the_channel_next_to_the_service_in_the_error_log_to_tell_two_webhooks_of_one_service_apart(  # noqa: E501
    error_log: Callable[[], str],
) -> None:
    SendBanAlerts.unthrottled(
        AlertChannels(
            {
                "ops": RecordingSender(AlertFailed.status("Slack", 404)),
                "security": RecordingSender(AlertFailed.status("Slack", 404)),
            }
        )
    )(escalated())

    log = error_log()

    assert "Shieldon could not send an alert through ops: Slack answered with HTTP 404." in log
    assert "Shieldon could not send an alert through security: Slack answered with HTTP 404." in log


def test_describes_a_failure_safely_for_a_logger_of_your_own() -> None:
    assert AlertLog.describe(AlertFailed.status("Slack", 404)) == "Slack answered with HTTP 404."
    assert (
        AlertLog.describe(RuntimeError("https://hooks.slack.com/services/T0/B0/secret"))
        == "RuntimeError"
    )


# -- Python-only cases ---------------------------------------------------------


def test_refuses_one_string_for_the_kinds() -> None:
    with pytest.raises(
        TypeError, match=r"^The alert kinds must be a list of kinds, not one string\.$"
    ):
        SendBanAlerts.unthrottled(AlertChannels({}), kinds="manual_ban")


def test_describes_an_invalid_alert_setting_in_full() -> None:
    assert AlertLog.describe(InvalidAlertSetting("Bad window.", "window")) == "Bad window."


def test_ignores_events_other_than_bans(ctx: Context) -> None:
    alerts = SendBanAlerts.unthrottled(AlertChannels({"test": ctx.sender}))

    alerts(object())

    assert ctx.sender.alerts == []


class _FalsyWriter:
    """A writer that is falsy, as a writer that is also an empty Mapping would be."""

    def __init__(self) -> None:
        self.calls = 0

    def __bool__(self) -> bool:
        return False

    def _write(self, _: object) -> Alert:
        self.calls += 1
        return Alert(None, "mine", "")

    for_ban = summary = test = _write


@pytest.mark.parametrize("throttled", [True, False])
def test_keeps_a_writer_that_is_falsy(ctx: Context, throttled: bool) -> None:
    writer = _FalsyWriter()
    channels = AlertChannels({"test": ctx.sender})
    alerts = (
        SendBanAlerts.throttled(
            channels, AlertThrottle(InMemoryCounterStore(ctx.clock), ctx.clock), writer
        )
        if throttled
        else SendBanAlerts.unthrottled(channels, writer)
    )

    alerts(escalated())

    assert ctx.sender.subjects() == ["mine"]
    assert writer.calls == 1


def test_builds_the_default_writer_without_a_time_zone_database(
    ctx: Context, monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_database(name: str) -> object:
        raise LookupError(name)

    monkeypatch.setattr("shieldon.alerts.alert_composer.ZoneInfo", no_database)
    channels = AlertChannels({"test": ctx.sender})

    SendBanAlerts.throttled(channels, AlertThrottle(InMemoryCounterStore(ctx.clock), ctx.clock))(
        escalated()
    )
    SendBanAlerts.unthrottled(channels)(escalated("192.0.2.2"))

    assert len(ctx.sender.subjects()) == 2
