"""The panel's pipeline switches in force: real requests through the middleware, no restart.

The firewall ``Setup.firewall()`` builds runs ``Setup.pipeline``: the
stages as the Rule components page stores them (``ArrangePipeline`` over
``UpdateSettings``, the write path the panel's stores offer). Each test
sends requests through the WSGI or ASGI middleware, changes what is
stored, and sends the next request through the same firewall object.
"""

import json
import sqlite3
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from tests.fakes.databases import configured, open_connection, random_prefix
from tests.fakes.fake_captcha import FakeCaptcha
from tests.fakes.fake_resolver import FakeResolver
from tests.fakes.panel_cases import Client
from tests.fakes.panels import FAST_HASHER, NOW, SECRET_KEY, seed_accounts
from tests.fakes.recording_dispatcher import RecordingDispatcher
from tests.middleware import test_asgi
from tests.middleware.test_wsgi import Answer, app, call

from shieldon.actions.arrange_pipeline import ArrangePipeline
from shieldon.actions.update_settings import UpdateSettings
from shieldon.clock.frozen_clock import FrozenClock
from shieldon.components.component import Component
from shieldon.config import Setup, ShieldonConfig, build
from shieldon.contracts.sql_connection import SqlConnection
from shieldon.enums.reason import Reason
from shieldon.events.visitor_blocked import VisitorBlocked
from shieldon.firewall import Firewall
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.rules.user_agent_rule import UserAgentRule
from shieldon.inspection.stage_description import StageDescription
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.middleware.asgi import AsgiMiddleware
from shieldon.middleware.guard import Guard
from shieldon.middleware.wsgi import WsgiMiddleware
from shieldon.panel.panel import Panel
from shieldon.panel.storage.panel_schema import PanelSchema
from shieldon.pipeline.pipeline_catalog import stage_name
from shieldon.pipeline.pipeline_layout import PipelineLayout
from shieldon.pipeline.stage_context import StageContext
from shieldon.storage.sql.sql_schema import SqlSchema

BOT = "AhrefsBot/7.0"  # in rules.user_agent.deny by default
OLD_ADMIN: dict[str, object] = {
    "name": "Old admin paths",
    "description": "",
    "match": "any",
    "action": "deny",
    "conditions": [{"field": "path", "operator": "prefix", "value": "/old-admin"}],
}


def setup_of(config: ShieldonConfig | None = None, **options: Any) -> Setup:
    return build(
        config if config is not None else ShieldonConfig(),
        clock=FrozenClock(NOW),
        resolver=FakeResolver(),
        hasher=FAST_HASHER,
        **options,
    )


def site(setup: Setup, events: RecordingDispatcher | None = None) -> WsgiMiddleware:
    return WsgiMiddleware(app, Guard(setup.firewall(events=events)))


def current_layout(setup: Setup) -> PipelineLayout:
    """The layout the page edits: every stored component listed."""
    return setup.pipeline.catalog.layout(setup.pipeline.settings.load())


def arrange(
    setup: Setup,
    order: list[str] | None = None,
    off: Sequence[str] = (),
    on: Sequence[str] = (),
) -> None:
    """What the Rule components page saves when switches are flipped: ``off`` off, ``on`` on.

    Every other stage keeps its switch; ``order`` is the new order (the
    current one by default).
    """
    loader = setup.pipeline.settings
    layout = current_layout(setup)
    disabled = [
        entry.id() for entry in layout.entries if not entry.enabled and entry.id() not in on
    ]
    update = UpdateSettings(loader.repository, loader.schema, loader.static())
    ArrangePipeline(update)(layout, order if order is not None else layout.ids(), [*disabled, *off])


def request(middleware: WsgiMiddleware, ip: str, path: str = "/shop", agent: str = "") -> Answer:
    return call(middleware, ip, path=path, HTTP_USER_AGENT=agent)


def blocked(answer: Answer) -> bool:
    return answer.status.startswith("403")


def test_a_stage_switched_off_lets_the_next_request_through_and_on_again_blocks_it() -> None:
    setup = setup_of()
    middleware = site(setup)

    assert blocked(request(middleware, "192.0.2.10", agent=BOT))

    arrange(setup, off=["user_agent"])
    assert request(middleware, "192.0.2.11", agent=BOT).status == "200 OK"

    arrange(setup, on=["user_agent"])
    assert blocked(request(middleware, "192.0.2.12", agent=BOT))


def test_reordering_two_deciding_stages_changes_the_decision() -> None:
    setup = setup_of()
    setup.settings.put({"rules.header.require": ["Accept"]})
    events = RecordingDispatcher()
    middleware = site(setup, events)

    assert blocked(request(middleware, "192.0.2.20", agent=BOT))

    order = current_layout(setup).ids()
    order.remove("header")
    order.insert(order.index("user_agent"), "header")
    arrange(setup, order)
    assert blocked(request(middleware, "192.0.2.21", agent=BOT))

    reasons = [event.verdict.reason for event in events.events if isinstance(event, VisitorBlocked)]
    assert reasons == [Reason.USER_AGENT_DENIED, Reason.HEADER_DENIED]
    stages = setup.pipeline.current().stages()
    assert stages.index("header") < stages.index("user_agent")


def test_a_component_switched_on_decides_and_switched_off_does_not() -> None:
    setup = setup_of()
    middleware = site(setup)
    stage = setup.components.add(Component.from_dict(OLD_ADMIN)).stage_id()

    assert request(middleware, "192.0.2.30", "/old-admin/x").status == "200 OK"

    arrange(setup, on=[stage])
    assert stage in setup.pipeline.current().stages()
    assert blocked(request(middleware, "192.0.2.31", "/old-admin/x"))
    assert request(middleware, "192.0.2.32", "/shop").status == "200 OK"

    arrange(setup, off=[stage])
    assert request(middleware, "192.0.2.33", "/old-admin/x").status == "200 OK"


def test_a_change_made_through_one_process_is_in_force_in_the_other_on_asgi(
    tmp_path: Path,
) -> None:
    config = ShieldonConfig.from_mapping(
        {"database": {"path": str(tmp_path / "shieldon.sqlite")}}, env={}
    )

    with setup_of(config) as first, setup_of(config) as second:
        first.migrate()
        other = AsgiMiddleware(test_asgi.App(), Guard(second.firewall()))

        def status(ip: str) -> int:
            scope = test_asgi.scope(ip, headers=[(b"user-agent", BOT.encode())])

            return test_asgi.call(other, scope).status

        assert status("192.0.2.40") == 403

        arrange(first, off=["user_agent"])
        assert status("192.0.2.41") == 200

        arrange(first, on=["user_agent"])
        assert status("192.0.2.42") == 403


@pytest.fixture(params=configured())
def two_connections(
    request: pytest.FixtureRequest, tmp_path: Path
) -> Iterator[tuple[str, SqlConnection, SqlConnection]]:
    """Two connections to one database, as two processes have: SQLite's on a file."""
    dialect = request.param

    if dialect == "sqlite":
        path = tmp_path / "shared.sqlite"
        connections: list[SqlConnection] = [
            sqlite3.connect(path, check_same_thread=False) for _ in range(2)
        ]
    else:
        opened = [open_connection(dialect) for _ in range(2)]
        connections = [connection for connection in opened if connection is not None]

    yield dialect, connections[0], connections[1]

    for connection in connections:
        close = getattr(connection, "close", None)

        if callable(close):
            close()


def test_two_processes_on_one_sql_database_share_the_switches_and_the_components(
    two_connections: tuple[str, SqlConnection, SqlConnection],
) -> None:
    dialect, one, two = two_connections
    prefix = random_prefix()

    def config(connection: SqlConnection) -> ShieldonConfig:
        return ShieldonConfig.from_mapping(
            {"database": {"driver": dialect, "connection": connection, "prefix": prefix}},
            env={},
        )

    first, second = setup_of(config(one)), setup_of(config(two))
    first.migrate()
    db = first.database
    assert db is not None

    try:
        other = site(second)
        assert blocked(request(other, "192.0.2.90", agent=BOT))

        arrange(first, off=["user_agent"])
        assert request(other, "192.0.2.91", agent=BOT).status == "200 OK"

        stage = first.components.add(Component.from_dict(OLD_ADMIN)).stage_id()
        assert request(other, "192.0.2.92", "/old-admin/x").status == "200 OK"

        arrange(first, on=[stage])
        assert blocked(request(other, "192.0.2.93", "/old-admin/x"))
        assert stage in second.pipeline.current().stages()

        arrange(first, off=[stage], on=["user_agent"])
        assert request(other, "192.0.2.94", "/old-admin/x").status == "200 OK"
        assert blocked(request(other, "192.0.2.95", agent=BOT))
    finally:
        PanelSchema(db).drop()
        SqlSchema(db).drop()


@dataclass
class Counted:
    """A stage factory that counts its calls and keeps what it was called with."""

    contexts: list[StageContext] = field(default_factory=list)

    @property
    def calls(self) -> int:
        return len(self.contexts)

    def __call__(self, context: StageContext) -> "Geo":
        self.contexts.append(context)

        return Geo()


class Geo:
    """An app's stage: denies 198.51.100.1."""

    @classmethod
    def describe(cls) -> StageDescription:
        return StageDescription.for_class("geo")

    def inspect(self, visitor: Visitor) -> Verdict | None:
        return Verdict.deny(Reason.CUSTOM_RULE, "geo") if visitor.ip == "198.51.100.1" else None


def test_a_stage_switched_off_is_never_built_and_an_unchanged_state_builds_nothing() -> None:
    rdns = Counted()
    geo = Counted()
    setup = setup_of(stages=["ip", Geo, "user_agent"], factories={"rdns": rdns, "geo": geo})
    middleware = site(setup)

    for n in range(5):
        assert request(middleware, f"192.0.2.{50 + n}").status == "200 OK"

    assert rdns.calls == 0  # Not in the stages: offered, switched off, never built.
    assert geo.calls == 1  # Built once, then reused while nothing changed.
    assert blocked(request(middleware, "198.51.100.1"))
    assert geo.calls == 1

    arrange(setup, off=["geo"])
    assert request(middleware, "198.51.100.1").status == "200 OK"
    assert geo.calls == 1  # Switched off: not built again.

    setup.settings.put({"rules.ip.deny": ["203.0.113.0/24"]})
    arrange(setup, on=["geo", "rdns"])  # Both built from the settings now in force.
    request(middleware, "192.0.2.60")
    assert (rdns.calls, geo.calls) == (1, 2)
    assert rdns.contexts[0].settings.strings("rules.ip.deny") == ["203.0.113.0/24"]
    assert rdns.contexts[0].layout.is_enabled("rdns")


def panel_config() -> ShieldonConfig:
    return ShieldonConfig.from_mapping(
        {"panel": {"secret_key": SECRET_KEY, "secure_cookie": False}}, env={}
    )


def panel_of(setup: Setup) -> Client:
    """The panel of ``setup``, ada signed in."""
    seed_accounts(setup.accounts, FAST_HASHER, SECRET_KEY)
    signed = Client(Panel(setup.panel_options()), FrozenClock(NOW))
    signed.sign_in("ada")

    return signed


def read(signed: Client, path: str) -> Any:
    return json.loads(signed.send({"method": "GET", "path": path}).body)


def test_the_panel_shows_the_stages_the_firewall_runs() -> None:
    setup = setup_of(panel_config())
    middleware = site(setup)
    stage = setup.components.add(Component.from_dict(OLD_ADMIN)).stage_id()
    order = current_layout(setup).ids()
    order.remove("frequency")
    order.append("frequency")
    arrange(setup, order, off=["header", "probes"], on=[stage])
    request(middleware, "192.0.2.80")

    ran = setup.pipeline.current()
    signed = panel_of(setup)
    names = {entry.id(): stage_name(entry) for entry in ran.layout.entries}
    shown = read(signed, "/api/components")["stages"]

    assert [entry["id"] for entry in shown if entry["enabled"]] == ran.stages()
    assert read(signed, "/api/dashboard")["status"]["stages"] == [names[id] for id in ran.stages()]
    assert stage in ran.stages()
    assert ran.stages()[-1] == "frequency"
    assert "header" not in ran.stages()
    assert [check["status"] for check in read(signed, "/api/system")["health"]["checks"]].count(
        "fail"
    ) == 0
    assert any(
        "the stored layout builds" in check["detail"] and check["status"] == "ok"
        for check in read(signed, "/api/system")["health"]["checks"]
    )


def test_a_pipeline_built_in_code_runs_as_given_and_the_panel_says_the_switches_do_not_apply() -> (
    None
):
    setup = setup_of(panel_config())
    middleware = WsgiMiddleware(
        app, Guard(setup.firewall(InspectionPipeline([UserAgentRule([BOT])])))
    )

    arrange(setup, off=["user_agent"])
    assert blocked(request(middleware, "192.0.2.70", agent=BOT))
    assert setup.pipeline.bypassed
    signed = panel_of(setup)
    assert any(
        "built in code" in check["detail"] and check["status"] == "warn"
        for check in read(signed, "/api/system")["health"]["checks"]
    )

    # The last Setup.firewall() call counts: one without a pipeline clears the warning.
    assert request(site(setup), "192.0.2.71", agent=BOT).status == "200 OK"
    assert not bypassed(setup)
    checks = read(signed, "/api/system")["health"]["checks"]
    assert not any("built in code" in check["detail"] for check in checks)


def in_force(signed: Client) -> dict[str, Any]:
    """The System page's row that says whether the stored stages build."""
    checks = read(signed, "/api/system")["health"]["checks"]

    found: dict[str, Any] = next(check for check in checks if "Setup.firewall()" in check["detail"])

    return found


def bypassed(setup: Setup) -> bool:
    """Whether the setup's last firewall() call ran a pipeline built in code (read anew)."""
    return setup.pipeline.instead is not None


def test_a_firewall_built_by_hand_is_not_seen_by_the_panel_and_the_page_claims_no_more() -> None:
    # The documented limit: Firewall(...) built by hand never tells the setup.
    setup = setup_of(panel_config())
    middleware = WsgiMiddleware(app, Guard(Firewall(InspectionPipeline([UserAgentRule([BOT])]))))

    arrange(setup, off=["user_agent"])
    assert blocked(request(middleware, "192.0.2.72", agent=BOT))
    assert not setup.pipeline.bypassed

    row = in_force(panel_of(setup))
    # OK, saying only what the panel knows: the stored stages build, and
    # what it cannot see.
    assert row["status"] == "ok"
    assert "which Setup.firewall() runs" in row["detail"]
    assert "a Firewall built by hand" in row["detail"]
    assert "cannot be seen from here" in row["detail"]
    assert "in force in the firewall" not in row["detail"]


def test_a_pipeline_given_in_another_process_is_not_seen_by_that_process_s_panel(
    tmp_path: Path,
) -> None:
    # The documented limit: nothing is stored, so the bypass is the process's own.
    config = ShieldonConfig.from_mapping(
        {
            "database": {"driver": "sqlite", "path": str(tmp_path / "shieldon.sqlite")},
            "panel": {"secret_key": SECRET_KEY, "secure_cookie": False},
        },
        env={},
    )
    firewall_process = setup_of(config)
    firewall_process.migrate()
    panel_process = setup_of(config)

    try:
        firewall_process.firewall(InspectionPipeline([UserAgentRule([BOT])]))

        assert firewall_process.pipeline.bypassed
        assert not panel_process.pipeline.bypassed
        assert in_force(panel_of(panel_process))["status"] == "ok"
    finally:
        firewall_process.close()
        panel_process.close()


@dataclass
class Recording:
    """A pipeline built in code that records whose counts were reset."""

    stages: InspectionPipeline
    reset_for: list[str] = field(default_factory=list)

    def inspect(self, visitor: Visitor) -> Verdict:
        return self.stages.inspect(visitor)

    def reset(self, visitor: Visitor) -> None:
        self.reset_for.append(visitor.ip)


def test_resolving_a_challenge_resets_the_counts_of_the_pipeline_the_firewall_runs() -> None:
    setup = setup_of()
    custom = Recording(InspectionPipeline([UserAgentRule([BOT])]))
    passed = {"answer": "human"}

    setup.firewall(custom)
    assert setup.pipeline.instead is custom
    setup.resolve_challenge()(Visitor("192.0.2.90"), FakeCaptcha(), passed)
    assert custom.reset_for == ["192.0.2.90"]

    # Once the firewall runs the stored layout again, its counts are reset instead.
    setup.firewall()
    assert not bypassed(setup)
    setup.resolve_challenge()(Visitor("192.0.2.91"), FakeCaptcha(), passed)
    assert custom.reset_for == ["192.0.2.90"]
    setup.resolve_challenge(custom)(Visitor("192.0.2.92"), FakeCaptcha(), passed)
    assert custom.reset_for == ["192.0.2.90", "192.0.2.92"]
