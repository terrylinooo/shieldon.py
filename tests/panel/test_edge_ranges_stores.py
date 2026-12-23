"""Every EdgeRangesSource keeps the panel's edits alike: in memory, in a directory and in SQL."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from tests.fakes.databases import configured, open_connection, random_prefix

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.edge_ranges import EdgeRanges
from shieldon.panel.firewall.edge_ranges_source import (
    EdgeRangesSource,
    InMemoryEdgeRanges,
    ShippedEdgeRanges,
)
from shieldon.panel.firewall.sql_edge_ranges import SqlEdgeRanges
from shieldon.panel.storage.panel_schema import PanelSchema
from shieldon.storage.sql.database import Database

CLOCK = FrozenClock(1_765_000_000)


@pytest.fixture(params=configured())
def db(request: pytest.FixtureRequest) -> Iterator[Database]:
    connection = open_connection(request.param)
    assert connection is not None
    database = Database(connection, random_prefix())
    schema = PanelSchema(database)
    schema.create()
    yield database
    schema.drop()
    close = getattr(connection, "close", None)

    if callable(close):
        close()


@pytest.fixture(params=["memory", "directory", "sql"])
def source(request: pytest.FixtureRequest, db: Database, tmp_path: Path) -> EdgeRangesSource:
    if request.param == "memory":
        return InMemoryEdgeRanges()

    if request.param == "directory":
        return ShippedEdgeRanges(str(tmp_path))

    return SqlEdgeRanges(db, CLOCK)


def test_keeps_an_edit_until_it_is_forgotten(source: EdgeRangesSource) -> None:
    shipped = EdgeRanges.shipped(TrustedEdge.CLOUDFLARE)

    assert source.ranges(TrustedEdge.CLOUDFLARE) == shipped

    kept = source.put(
        TrustedEdge.CLOUDFLARE, ["5.6.7.0/24"], "2026-12-01", "https://example.com", "2026-12-24"
    )

    assert kept.ranges == ("5.6.7.0/24",)
    assert kept.edited == "2026-12-24"
    assert source.ranges(TrustedEdge.CLOUDFLARE) == kept
    assert source.ranges(TrustedEdge.AWS) == EdgeRanges.shipped(TrustedEdge.AWS)

    again = source.put(TrustedEdge.CLOUDFLARE, ["5.6.8.0/24"], "2026-12-02", "https://example.com")

    assert source.ranges(TrustedEdge.CLOUDFLARE).ranges == ("5.6.8.0/24",)
    assert again.edited is None
    assert source.forget(TrustedEdge.CLOUDFLARE) == shipped
    assert source.forget(TrustedEdge.CLOUDFLARE) == shipped
    assert source.ranges(TrustedEdge.CLOUDFLARE) == shipped


def test_a_server_reads_the_table_again_once_its_minute_is_over(db: Database) -> None:
    clock = FrozenClock(1_765_000_000)
    one, other = SqlEdgeRanges(db, clock), SqlEdgeRanges(db, clock)
    before = other.ranges(TrustedEdge.AWS)

    one.put(TrustedEdge.AWS, ["5.6.7.0/24"], "2026-12-01", "https://example.com")

    assert other.ranges(TrustedEdge.AWS) is before

    clock.advance(SqlEdgeRanges.MEMORY_SECONDS)

    assert other.ranges(TrustedEdge.AWS).ranges == ("5.6.7.0/24",)
