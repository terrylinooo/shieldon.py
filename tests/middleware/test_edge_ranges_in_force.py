"""The Edge firewalls page's range edits in force: the client's address read behind the edge.

``build(trusted_edge=...)`` makes ``Setup.visitors()`` read the client's
address from the edge's header, trusting the ranges in force in the same
store the page edits. Each test edits the ranges through the panel's
HTTP API and sends the next request through the WSGI or ASGI middleware
of the same process, or of another "server" on the same SQLite file.
"""

import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from tests.fakes.panel_cases import Client
from tests.fakes.panels import SECRET_KEY
from tests.middleware import test_asgi
from tests.middleware.test_pipeline_in_force import panel_config, panel_of, setup_of
from tests.middleware.test_wsgi import Answer, app, call

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.config import ConfigError, Setup, ShieldonConfig
from shieldon.enums.reason import Reason
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory
from shieldon.middleware.asgi import AsgiMiddleware
from shieldon.middleware.wsgi import WsgiMiddleware
from shieldon.panel.firewall.edge_ranges_source import ShippedEdgeRanges
from shieldon.panel.firewall.sql_edge_ranges import SqlEdgeRanges
from shieldon.rules.rule import Rule

CLOUDFLARE_PEER = "173.245.48.1"  # in Cloudflare's shipped ranges
OWN_PEER = "5.6.7.8"  # not, until the panel adds 5.6.7.0/24
BANNED = "203.0.113.9"


def site(setup: Setup) -> WsgiMiddleware:
    return WsgiMiddleware(app, setup.guard(), visitors=setup.visitors())


def through(middleware: WsgiMiddleware, peer: str, client: str = BANNED) -> Answer:
    return call(middleware, peer, HTTP_CF_CONNECTING_IP=client)


def blocked(answer: Answer) -> bool:
    return answer.status.startswith("403")


def send(signed: Client, method: str, path: str, body: Any = None) -> Any:
    spec: dict[str, Any] = {"method": method, "path": path}

    if body is not None:
        spec["body"] = body

    response = signed.send(spec)
    assert response.status == 200, response.body

    return response


def banned(setup: Setup) -> Setup:
    setup.rules.save(Rule.deny(BANNED, Reason.MANUAL_BAN, setup.clock.now()))

    return setup


def test_a_range_added_reset_and_removed_on_the_page_decides_the_next_request() -> None:
    setup = banned(setup_of(panel_config(), trusted_edge=TrustedEdge.CLOUDFLARE))
    middleware = site(setup)
    signed = panel_of(setup)

    assert blocked(through(middleware, CLOUDFLARE_PEER))
    # An address outside the edge's ranges cannot name the client.
    assert through(middleware, OWN_PEER).status == "200 OK"

    send(signed, "POST", "/api/edge/ranges/cloudflare", {"ranges": ["5.6.7.0/24"]})

    assert blocked(through(middleware, OWN_PEER))
    scope = test_asgi.scope(OWN_PEER, headers=[(b"cf-connecting-ip", BANNED.encode())])
    asgi = AsgiMiddleware(test_asgi.App(), setup.guard(), visitors=setup.visitors())
    assert test_asgi.call(asgi, scope).status == 403

    send(signed, "POST", "/api/edge/ranges/cloudflare/reset")

    assert through(middleware, OWN_PEER).status == "200 OK"
    assert blocked(through(middleware, CLOUDFLARE_PEER))

    send(signed, "DELETE", "/api/edge/ranges/cloudflare", {"ranges": ["173.245.48.0/20"]})

    assert through(middleware, CLOUDFLARE_PEER).status == "200 OK"


def test_the_panel_says_which_edge_the_firewall_trusts() -> None:
    signed = panel_of(setup_of(panel_config(), trusted_edge=TrustedEdge.CLOUDFLARE))
    edges = json.loads(send(signed, "GET", "/api/edge/ranges").body)

    assert json.loads(send(signed, "GET", "/api/edge").body)["trusted_proxy"] == "cloudflare"
    assert edges["preset"] == "cloudflare"
    assert [edge["active"] for edge in edges["edges"]] == [True, False, False, False]

    plain = panel_of(setup_of(panel_config()))

    assert json.loads(send(plain, "GET", "/api/edge").body)["trusted_proxy"] is None
    assert json.loads(send(plain, "GET", "/api/edge/ranges").body)["preset"] is None


def test_an_edit_on_one_server_is_in_force_on_another_within_a_minute(tmp_path: Path) -> None:
    def server() -> Setup:
        config = ShieldonConfig.from_mapping(
            {
                "database": {"driver": "sqlite", "path": str(tmp_path / "shieldon.sqlite")},
                "panel": {"secret_key": SECRET_KEY, "secure_cookie": False},
            },
            env={},
        )
        return setup_of(config, trusted_edge=TrustedEdge.CLOUDFLARE)

    one = server()
    one.migrate()
    banned(one)
    other = server()
    other_site = site(other)
    clock = other.clock
    assert isinstance(clock, FrozenClock)
    assert isinstance(other.edge_ranges, SqlEdgeRanges)
    assert through(other_site, OWN_PEER).status == "200 OK"

    send(panel_of(one), "POST", "/api/edge/ranges/cloudflare", {"ranges": ["5.6.7.0/24"]})

    assert blocked(through(site(one), OWN_PEER))
    # The other server read the ranges less than a minute ago.
    assert through(other_site, OWN_PEER).status == "200 OK"

    clock.advance(SqlEdgeRanges.MEMORY_SECONDS)

    assert blocked(through(other_site, OWN_PEER))
    one.close()
    other.close()


def test_a_copy_that_cannot_be_read_or_used_falls_back_to_the_shipped_ranges(
    tmp_path: Path,
) -> None:
    path = tmp_path / "shieldon.sqlite"
    config = ShieldonConfig.from_mapping({"database": {"path": str(path)}}, env={})
    setup = setup_of(config)
    ranges = setup.edge_ranges

    # No table yet.
    missing = ranges.ranges(TrustedEdge.CLOUDFLARE)
    assert not missing.refreshed
    assert missing.problem is not None
    assert "cannot be read (OperationalError)" in missing.problem

    with pytest.raises(RuntimeError, match='run "shieldon migrate"'):
        ranges.put(TrustedEdge.AWS, ["192.0.2.0/24"], "2026-12-01", "https://example.com")

    with pytest.raises(RuntimeError, match='run "shieldon migrate"'):
        ranges.forget(TrustedEdge.AWS)

    setup.migrate()
    connection = sqlite3.connect(path)
    connection.execute(
        "INSERT INTO shieldon_panel_files (name, type, content, updated_at) "
        "VALUES ('edge-ranges.google', 'application/json', 'not json', 0)"
    )
    connection.commit()
    connection.close()

    broken = ranges.ranges(TrustedEdge.GOOGLE)
    assert not broken.refreshed
    assert broken.problem is not None
    assert "could not be used" in broken.problem

    kept = ranges.put(TrustedEdge.AZURE, ["192.0.2.0/24"], "2026-12-01", "https://example.com")
    assert kept.refreshed
    assert ranges.ranges(TrustedEdge.AZURE) == kept
    assert not ranges.forget(TrustedEdge.AZURE).refreshed
    assert not ranges.ranges(TrustedEdge.AZURE).refreshed
    setup.close()


def test_a_directory_of_files_is_read_again_when_a_file_changes(tmp_path: Path) -> None:
    ranges = ShippedEdgeRanges(str(tmp_path))
    setup = banned(
        setup_of(panel_config(), trusted_edge=TrustedEdge.CLOUDFLARE, edge_ranges=ranges)
    )
    middleware = site(setup)
    first = ranges.ranges(TrustedEdge.CLOUDFLARE)

    assert ranges.ranges(TrustedEdge.CLOUDFLARE) is first

    send(panel_of(setup), "POST", "/api/edge/ranges/cloudflare", {"ranges": ["5.6.7.0/24"]})

    assert blocked(through(middleware, OWN_PEER))
    assert ShippedEdgeRanges().ranges(TrustedEdge.AWS) is not None


def test_the_edge_and_a_factory_of_the_site_s_own_are_one_or_the_other() -> None:
    with pytest.raises(ConfigError, match="not both") as raised:
        setup_of(trusted_edge=TrustedEdge.CLOUDFLARE, visitors=VisitorFactory())

    assert raised.value.key == "trusted_edge"

    with pytest.raises(ConfigError) as raised:
        setup_of(trusted_edge=TrustedEdge.CLOUDFLARE, edge_proxies=["not an address"])

    assert raised.value.key == "edge_proxies"

    own = VisitorFactory(["10.0.0.1"])
    assert setup_of(visitors=own).visitors() is own


def test_the_edge_s_factory_trusts_the_site_s_own_proxies_and_a_unix_socket() -> None:
    setup = banned(
        setup_of(
            trusted_edge=TrustedEdge.CLOUDFLARE,
            edge_proxies=["10.0.0.1"],
            trust_unix_socket=True,
        )
    )
    factory = VisitorFactory.of(setup.visitors())

    assert factory is VisitorFactory.of(setup.visitors())
    assert factory.client_ip_from("10.0.0.1", {"cf-connecting-ip": BANNED}) == BANNED
    assert factory.client_ip_from("", {"cf-connecting-ip": BANNED}) == BANNED
