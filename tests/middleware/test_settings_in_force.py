"""Every setting the Settings page stores, in force on the next real request or run.

The stages' own settings are read when the pipeline is built (see
``test_pipeline_in_force``); the others are read by what runs around the
stages: the temporary bans and the CAPTCHA of ``Setup.guard()``, the
pages, the alerts, the clean-up and the edge sync. Each test changes the
setting through the panel's HTTP API (``PUT /api/settings``, signed in,
with the CSRF token) and checks it on the next request through the WSGI
or ASGI middleware, or on the next ``Setup.prune()`` / ``Setup.sync_edge()``,
with nothing restarted.
"""

import io
import json
import logging
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from tests.fakes.fake_cloudflare import ACCOUNT, LIST, TOKEN, FakeCloudflare
from tests.fakes.fake_resolver import FakeResolver
from tests.fakes.panel_cases import Client
from tests.fakes.panels import FAST_HASHER, NOW, SECRET_KEY
from tests.fakes.recording_sender import RecordingSender
from tests.middleware import test_asgi
from tests.middleware.test_pipeline_in_force import BOT, panel_config, panel_of, setup_of
from tests.middleware.test_wsgi import Answer, app, call

from shieldon.alerts.alert_channels import AlertChannels
from shieldon.alerts.alert_throttle import AlertThrottle
from shieldon.captcha.form_options import FormOptions
from shieldon.cli.admin import Console
from shieldon.cli.main import main
from shieldon.clock.frozen_clock import FrozenClock
from shieldon.config import Setup, ShieldonConfig, build
from shieldon.dispatch.event_dispatcher import EventDispatcher
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.events.ip_banned import IpBanned
from shieldon.inspection.visitor import Visitor
from shieldon.logs.log_entry import LogEntry
from shieldon.middleware.asgi import AsgiMiddleware
from shieldon.middleware.wsgi import WsgiMiddleware
from shieldon.panel.firewall.edge_setup import EdgeSetup
from shieldon.panel.firewall.edge_syncs import EdgeSyncs
from shieldon.rules.rule import Rule
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.storage.in_memory_edge_state_repository import InMemoryEdgeStateRepository

# Six requests in one second trip filters.frequency.per_second (5).
BURST = 6
# Only the scheduled sync pushes: the panel's own after a change is off.
CLOUDFLARE = {
    "edge.sync_on_change": False,
    "edge.drivers": ["cloudflare"],
    "edge.providers.cloudflare.api_token": TOKEN,
    "edge.providers.cloudflare.account_id": ACCOUNT,
    "edge.providers.cloudflare.list_id": LIST,
}


class Labelled:
    """A CAPTCHA whose form says which driver drew it."""

    def __init__(self, name: str) -> None:
        self.name = name

    def form(self, visitor: Visitor, options: FormOptions) -> str:
        return f'<input name="answer" data-driver="{self.name}">'

    def verify(self, visitor: Visitor, input: Any) -> bool:
        return bool(input.get("answer") == "human")


def save(signed: Client, values: dict[str, Any], forget: list[str] | None = None) -> None:
    """What the Settings page sends when it saves."""
    response = signed.send(
        {
            "method": "PUT",
            "path": "/api/settings",
            "body": {"values": values, "forget": forget or []},
        }
    )
    assert response.status == 200, response.body


def refused(signed: Client, values: dict[str, Any]) -> dict[str, Any]:
    response = signed.send(
        {"method": "PUT", "path": "/api/settings", "body": {"values": values, "forget": []}}
    )
    assert response.status == 422, response.body

    return json.loads(response.body)  # type: ignore[no-any-return]


def read(signed: Client, path: str) -> Any:
    response = signed.send({"method": "GET", "path": path})
    assert response.status == 200, response.body

    return json.loads(response.body)


def guarded(setup: Setup) -> WsgiMiddleware:
    return WsgiMiddleware(app, setup.guard(), visitors=setup.visitors())


def burst(middleware: WsgiMiddleware, ip: str) -> Answer:
    """The answer to the last of a burst that trips the per-second limit."""
    answers = [call(middleware, ip) for _ in range(BURST)]
    assert answers[0].status == "200 OK"

    return answers[-1]


def asgi_status(setup: Setup, ip: str, agent: str = "") -> tuple[int, bytes]:
    middleware = AsgiMiddleware(test_asgi.App(), setup.guard(), visitors=setup.visitors())
    scope = test_asgi.scope(ip, headers=[(b"user-agent", agent.encode())])
    answer = test_asgi.call(middleware, scope)

    return answer.status, answer.body


# The settings every test below covers, and those the stages read when built.
OUTSIDE_THE_STAGES = {
    "bans.temporary_seconds": "test_the_temporary_ban_length_and_none_apply_from_the_next_request",
    "captcha.driver": "test_the_captcha_driver_switches_the_challenge_on_the_next_request",
    "pages.show_reason": "test_the_reason_and_the_contact_link_show_on_the_next_blocked_page",
    "pages.contact_url": "test_the_reason_and_the_contact_link_show_on_the_next_blocked_page",
    "logs.retention_days": "test_the_log_retention_applies_to_the_next_clean_up",
    "notifications.events": "test_the_alert_events_apply_to_the_next_ban",
    "edge.drivers": "test_the_edge_settings_apply_to_the_next_scheduled_sync",
    "edge.dry_run": "test_the_edge_settings_apply_to_the_next_scheduled_sync",
    "edge.max_entries": "test_the_edge_settings_apply_to_the_next_scheduled_sync",
    "edge.never_block": "test_the_edge_settings_apply_to_the_next_scheduled_sync",
    "edge.skip_trusted_bots": "test_trusted_crawlers_stay_off_the_edge_unless_switched_off",
    "edge.sync_on_change": "test_a_ban_the_firewall_makes_is_pushed_when_sync_on_change_is_on",
    "edge.providers.": "test_the_edge_settings_apply_to_the_next_scheduled_sync",
    # The Rule components page's layout: tests/middleware/test_panel_writes_in_force.py.
    "pipeline.": "test_a_stage_switched_off_in_the_panel_lets_the_bot_through_and_reset_blocks_it",
}
# Read by StageFactory as it builds a stage: test_every_stage_setting_is_in_the_next_pipeline.
STAGE_SETTINGS = (
    "rules.",
    "filters.",
    "honeypot.",
    "probes.",
    "bans.escalation.",
)


def test_every_setting_is_read_by_the_firewall_and_tested_here() -> None:
    for key in SettingsSchema.defaults().all():
        covered = [prefix for prefix in OUTSIDE_THE_STAGES if key.startswith(prefix)]

        assert covered or key.startswith(STAGE_SETTINGS), key

    names = set(globals()) | {
        "test_a_stage_switched_off_in_the_panel_lets_the_bot_through_and_reset_blocks_it"
    }
    assert set(OUTSIDE_THE_STAGES.values()) <= names


@pytest.mark.parametrize(
    ("key", "value"),
    [
        (key, value)
        for key, value in {
            "rules.ip.deny": ["203.0.113.0/24"],
            "rules.user_agent.deny_empty": True,
            "filters.frequency.per_minute": 7,
            "filters.cookie.limit": 9,
            "honeypot.ban_seconds": 600,
            "probes.ban_after": 4,
            "bans.escalation.enabled": True,
        }.items()
    ],
)
def test_every_stage_setting_is_in_the_next_pipeline(key: str, value: object) -> None:
    setup = setup_of(panel_config())
    middleware = guarded(setup)
    call(middleware, "192.0.2.1")

    save(panel_of(setup), {key: value})

    call(middleware, "192.0.2.2")
    assert setup.pipeline.current().settings.get(key) == value


def test_a_stage_setting_decides_the_next_request() -> None:
    setup = setup_of(panel_config())
    middleware = guarded(setup)
    assert call(middleware, "192.0.2.3").status == "200 OK"

    save(panel_of(setup), {"rules.user_agent.deny_empty": True})

    assert call(middleware, "192.0.2.3").status.startswith("403")


def test_the_temporary_ban_length_and_none_apply_from_the_next_request() -> None:
    setup = setup_of(panel_config())
    middleware = guarded(setup)
    signed = panel_of(setup)

    save(signed, {"bans.temporary_seconds": 120})
    answer = burst(middleware, "192.0.2.10")
    ban = setup.rules.find("192.0.2.10")

    assert answer.status.startswith("403")
    assert answer.headers["Retry-After"] == "120"
    assert ban is not None
    assert ban.expires_at == setup.clock.now() + timedelta(seconds=120)

    save(signed, {"bans.temporary_seconds": None})
    answer = burst(middleware, "192.0.2.11")

    assert answer.status.startswith("403")  # challenged by the filter, not banned
    assert setup.rules.find("192.0.2.11") is None

    save(signed, {}, ["bans.temporary_seconds"])
    burst(middleware, "192.0.2.12")
    ban = setup.rules.find("192.0.2.12")

    assert ban is not None
    assert ban.expires_at == setup.clock.now() + timedelta(seconds=3600)


def test_the_captcha_driver_switches_the_challenge_on_the_next_request() -> None:
    setup = setup_of(panel_config(), captchas={"image": Labelled("image"), "pow": Labelled("pow")})
    middleware = guarded(setup)
    signed = panel_of(setup)

    assert b'data-driver="image"' in burst(middleware, "192.0.2.20").body

    save(signed, {"captcha.driver": "pow"})

    assert b'data-driver="pow"' in burst(middleware, "192.0.2.21").body
    status, body = asgi_status(setup, "192.0.2.21")
    assert status == 403
    assert b'data-driver="pow"' in body

    # The challenge form is answered by the driver in force.
    answer = call(
        middleware,
        "192.0.2.21",
        method="POST",
        path="/shieldon/challenge",
        form={"answer": "human", "return": "/shop"},
    )
    assert answer.status.startswith("303")

    # Only the drivers the site gives are offered and taken.
    settings = read(signed, "/api/settings")["settings"]
    driver = next(entry for entry in settings if entry["key"] == "captcha.driver")
    assert driver["choices"] == ["image", "pow"]
    assert refused(signed, {"captcha.driver": "slider"})["errors"]["values"] == [
        'The CAPTCHA driver "slider" cannot be used: it is not one of image, pow.'
    ]


def test_a_captcha_driver_the_site_no_longer_gives_falls_back_to_the_first() -> None:
    setup = setup_of(panel_config(), captchas={"pow": Labelled("pow")})
    setup.settings.put({"captcha.driver": "image"})

    assert b'data-driver="pow"' in burst(guarded(setup), "192.0.2.25").body
    assert setup_of(panel_config()).captcha() is None


def test_without_captchas_the_driver_cannot_be_saved_and_a_challenge_is_blocked() -> None:
    setup = setup_of(panel_config())
    signed = panel_of(setup)

    answer = burst(guarded(setup), "192.0.2.26")

    assert answer.status.startswith("403")
    assert b"Access denied" in answer.body
    assert refused(signed, {"captcha.driver": "pow"})["errors"]["values"] == [
        'The CAPTCHA driver "pow" cannot be used: the site gives no CAPTCHA (build(captchas=...)).'
    ]


def test_the_reason_and_the_contact_link_show_on_the_next_blocked_page() -> None:
    setup = setup_of(panel_config())
    middleware = guarded(setup)
    signed = panel_of(setup)
    page = call(middleware, "192.0.2.30", HTTP_USER_AGENT=BOT).body

    assert b"Reason:" not in page
    assert b"Contact the site owner" not in page

    save(signed, {"pages.show_reason": True, "pages.contact_url": "mailto:abuse@example.com"})
    page = call(middleware, "192.0.2.30", HTTP_USER_AGENT=BOT).body

    assert b"Reason: <code>" in page
    assert b'<a href="mailto:abuse@example.com">Contact the site owner</a>' in page
    assert b"mailto:abuse@example.com" in asgi_status(setup, "192.0.2.31", BOT)[1]


def test_a_contact_link_that_may_not_be_shown_is_left_out_and_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    setup = setup_of(panel_config())
    save(panel_of(setup), {"pages.contact_url": "javascript:alert(1)"})

    with caplog.at_level("WARNING", "shieldon.pages"):
        page = call(guarded(setup), "192.0.2.32", HTTP_USER_AGENT=BOT).body

    assert b"javascript" not in page
    assert "the contact link is left out" in caplog.text


def test_the_log_retention_applies_to_the_next_clean_up() -> None:
    setup = setup_of(panel_config())
    now = setup.clock.now()

    for days in (2, 10, 40):
        setup.logs.append(
            LogEntry(
                ip="192.0.2.40",
                action=Action.DENY,
                reason=Reason.MANUAL_BAN,
                occurred_at=now - timedelta(days=days),
                detail=None,
                method="GET",
                path="/",
                user_agent="",
                id=None,
            )
        )

    signed = panel_of(setup)
    assert setup.prune().logs == 1  # 30 days by default

    save(signed, {"logs.retention_days": 5})

    assert setup.prune().logs == 1

    save(signed, {"logs.retention_days": None})

    assert setup.prune().logs == 0


def test_the_alert_events_apply_to_the_next_ban() -> None:
    sender = RecordingSender()
    alerts: list[Any] = []
    setup = setup_of(panel_config(), events=EventDispatcher({object: [alerts.append]}))
    listeners = setup.ban_alerts(AlertChannels({"recording": sender})).listeners()
    middleware = WsgiMiddleware(app, setup.guard(events=EventDispatcher(listeners)))
    signed = panel_of(setup)

    burst(middleware, "192.0.2.50")
    assert sender.alerts == []  # ban_escalated only, by default

    save(signed, {"notifications.events": ["temporary_ban", "manual_ban"]})
    burst(middleware, "192.0.2.51")

    assert [alert.kind for alert in sender.alerts] == ["temporary_ban"]

    save(signed, {"notifications.events": []})
    burst(middleware, "192.0.2.52")

    assert len(sender.alerts) == 1
    # The panel's own changes reach the site's events too.
    assert any(type(event).__name__ == "SettingsUpdated" for event in alerts)


def test_the_edge_settings_apply_to_the_next_scheduled_sync() -> None:
    cloudflare = FakeCloudflare()
    cloudflare.pending_polls = 0
    setup = setup_of(panel_config(), edge_http=cloudflare)
    signed = panel_of(setup)
    now = setup.clock.now()

    for ip in ("1.1.1.1", "8.8.8.8", "9.9.9.9"):
        setup.rules.save(Rule.deny(ip, Reason.MANUAL_BAN, now))

    with pytest.raises(ValueError, match="No edge firewall is switched on"):
        setup.sync_edge()

    save(signed, {**CLOUDFLARE, "edge.dry_run": True})
    dry_run, results = setup.sync_edge()

    assert dry_run
    assert results["cloudflare"].succeeded()
    assert cloudflare.ips() == []

    save(signed, {"edge.dry_run": False, "edge.never_block": ["9.9.9.9"]})
    dry_run, results = setup.sync_edge()

    assert not dry_run
    assert results["cloudflare"].succeeded(), results["cloudflare"].error
    assert sorted(cloudflare.ips()) == ["1.1.1.1", "8.8.8.8"]
    assert read(signed, "/api/edge")["syncs"][0]["added"] == 2

    save(signed, {"edge.max_entries": 1})
    setup.sync_edge()

    assert len(cloudflare.ips()) == 1


def test_trusted_crawlers_stay_off_the_edge_unless_switched_off() -> None:
    cloudflare = FakeCloudflare()
    cloudflare.pending_polls = 0
    host = "crawl-66-249-66-1.googlebot.com"
    setup = build(
        panel_config(),
        clock=FrozenClock(NOW),
        resolver=FakeResolver({"66.249.66.1": host}, {host: ["66.249.66.1"]}),
        hasher=FAST_HASHER,
        edge_http=cloudflare,
    )
    signed = panel_of(setup)
    # The crawler was verified on a visit, then banned by hand.
    visit = call(guarded(setup), "66.249.66.1", HTTP_USER_AGENT="Googlebot/2.1")
    assert visit.status == "200 OK"
    setup.rules.save(Rule.deny("66.249.66.1", Reason.MANUAL_BAN, setup.clock.now()))
    save(signed, CLOUDFLARE)

    setup.sync_edge()
    assert cloudflare.ips() == []

    save(signed, {"edge.skip_trusted_bots": False})
    setup.sync_edge()
    assert cloudflare.ips() == ["66.249.66.1"]


def test_a_ban_the_firewall_makes_is_pushed_when_sync_on_change_is_on() -> None:
    cloudflare = FakeCloudflare()
    cloudflare.pending_polls = 0
    setup = setup_of(panel_config(), edge_http=cloudflare)
    middleware = guarded(setup)
    signed = panel_of(setup)
    save(
        signed,
        {
            **CLOUDFLARE,
            "bans.escalation.enabled": True,
            "bans.escalation.attempts": 2,
        },
    )

    burst(middleware, "5.5.5.5")
    call(middleware, "5.5.5.5")
    call(middleware, "5.5.5.5")
    setup._background.wait(5)

    ban = setup.rules.find("5.5.5.5")
    assert ban is not None
    assert ban.expires_at is None  # escalated for good
    assert cloudflare.ips() == []

    save(signed, {"edge.sync_on_change": True})
    burst(middleware, "6.6.6.6")
    call(middleware, "6.6.6.6")
    call(middleware, "6.6.6.6")
    setup._background.wait(5)

    assert sorted(cloudflare.ips()) == ["5.5.5.5", "6.6.6.6"]


def test_the_edge_settings_the_cli_reads_are_those_the_panel_stored(tmp_path: Path) -> None:
    database = str(tmp_path / "shieldon.sqlite")
    config = ShieldonConfig.from_mapping(
        {
            "database": {"driver": "sqlite", "path": database},
            "panel": {"secret_key": SECRET_KEY, "secure_cookie": False},
        },
        env={},
    )
    cloudflare = FakeCloudflare()
    cloudflare.pending_polls = 0
    setup = setup_of(config, edge_http=cloudflare)
    setup.migrate()
    setup.rules.save(Rule.deny("4.4.4.4", Reason.MANUAL_BAN, setup.clock.now()))
    save(panel_of(setup), CLOUDFLARE)
    setup.close()

    out, err = io.StringIO(), io.StringIO()
    console = Console(io.StringIO(), out, err, input, False)
    env = {"SHIELDON_PANEL_SECRET_KEY": SECRET_KEY}
    status = main(
        ["edge-sync", "--database", database], console=console, env=env, edge_http=cloudflare
    )

    assert status == 0, err.getvalue()
    assert "OK   cloudflare (Cloudflare): 1 added" in out.getvalue()
    assert cloudflare.ips() == ["4.4.4.4"]


def test_throttled_alerts_read_the_events_too_and_a_failure_to_read_them_is_reported() -> None:
    setup = setup_of(panel_config())
    sender = RecordingSender()
    failures: list[str] = []
    throttle = AlertThrottle(setup.counters, setup.clock)
    alerts = setup.ban_alerts(
        AlertChannels({"recording": sender}),
        throttle,
        report=lambda error, source: failures.append(source),
    )
    setup.settings.put({"notifications.events": ["temporary_ban"]})
    ban = Rule.temporary_deny(
        "192.0.2.70",
        Reason.SECONDLY_LIMIT,
        setup.clock.now(),
        setup.clock.now() + timedelta(hours=1),
    )

    alerts(IpBanned(ban, manual=False))
    alerts.flush()
    assert len(sender.alerts) == 1

    setup.settings.put({"notifications.events": "not a list"})
    alerts(IpBanned(ban, manual=False))
    alerts.flush()

    assert failures == ["@settings", "@settings"]
    assert len(sender.alerts) == 1


class FullDisk(InMemoryEdgeStateRepository):  # type: ignore[misc]
    """An edge state that cannot record a sync."""

    def record(self, result: Any, at: Any) -> None:
        raise OSError("disk full at /secret/path")


def test_a_sync_in_the_background_runs_one_at_a_time_and_logs_a_failure(
    caplog: pytest.LogCaptureFixture,
) -> None:
    cloudflare = FakeCloudflare()
    cloudflare.pending_polls = 0
    provider = {"api_token": TOKEN, "account_id": ACCOUNT, "list_id": LIST}
    setup = setup_of(
        static_settings={"edge": {"drivers": ["cloudflare"], "providers": {"cloudflare": provider}}}
    )
    syncs = EdgeSyncs(
        setup.pipeline,
        EdgeSetup(cloudflare, None),
        setup.rules,
        FullDisk(),
        setup.clock,
        background=True,
    )
    setup.rules.save(Rule.deny("7.7.7.7", Reason.MANUAL_BAN, setup.clock.now()))
    banned = IpBanned(Rule.deny("7.7.7.7", Reason.MANUAL_BAN, setup.clock.now()), manual=True)

    # One that has not started yet takes the bans that come before it.
    syncs._pending = True
    syncs.dispatch(banned)
    assert syncs._thread is None
    syncs._pending = False

    with caplog.at_level(logging.ERROR, "shieldon.panel"):
        syncs.dispatch(banned)
        syncs.wait(5)

    assert cloudflare.ips() == ["7.7.7.7"]
    assert "could not sync the edge after a change: OSError" in caplog.text
    assert "/secret/path" not in caplog.text


def test_trusted_crawlers_are_not_looked_up_when_their_stage_is_off() -> None:
    cloudflare = FakeCloudflare()
    cloudflare.pending_polls = 0
    setup = setup_of(panel_config(), edge_http=cloudflare)
    signed = panel_of(setup)
    setup.rules.save(Rule.deny("66.249.66.1", Reason.MANUAL_BAN, setup.clock.now()))
    save(signed, CLOUDFLARE)
    setup.settings.put({"pipeline.disabled": ["trusted_bots"]})

    setup.sync_edge()

    assert cloudflare.ips() == ["66.249.66.1"]
