"""Every LogoStore keeps the uploaded logo alike: in memory and in SQL."""

import base64
from collections.abc import Iterator

import pytest
from tests.fakes.databases import configured, open_connection, random_prefix
from tests.fakes.logo_files import LogoFiles

from shieldon.branding.logo import Logo
from shieldon.panel.logo.in_memory_logo_store import InMemoryLogoStore
from shieldon.panel.logo.logo_store import LogoStore
from shieldon.panel.logo.sql_logo_store import NAME, SqlLogoStore
from shieldon.panel.storage.panel_schema import PANEL_TABLES, PanelSchema
from shieldon.storage.sql.database import Database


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


@pytest.fixture(params=["memory", "sql"])
def store(request: pytest.FixtureRequest, db: Database) -> LogoStore:
    return InMemoryLogoStore() if request.param == "memory" else SqlLogoStore(db)


def test_keeps_the_last_logo_put_until_it_is_forgotten(store: LogoStore) -> None:
    assert store.get() is None

    store.put(Logo(LogoFiles.SVG), 100)
    store.put(Logo(LogoFiles.png()), 200)
    kept = store.get()

    assert kept is not None
    assert kept.bytes == LogoFiles.png()
    assert kept.mime_type() == "image/png"

    store.forget()
    store.forget()

    assert store.get() is None


@pytest.mark.parametrize(
    "content",
    [
        "not base64 !",
        base64.b64encode(b"not an image").decode(),
        base64.b64encode(b'<svg xmlns="http://www.w3.org/2000/svg"><script/></svg>').decode(),
    ],
)
def test_reads_a_row_that_is_no_longer_a_valid_logo_as_none(db: Database, content: str) -> None:
    store = SqlLogoStore(db)
    store.put(Logo(LogoFiles.png()), 1)
    db.run(
        f"UPDATE {db.table('panel_files', PANEL_TABLES)} SET content = ? WHERE name = ?",
        (content, NAME),
    )

    assert store.get() is None


def test_reads_a_row_of_no_text_as_none(db: Database) -> None:
    db.run(
        f"INSERT INTO {db.table('panel_files', PANEL_TABLES)} (name, type, content, updated_at) "
        "VALUES (?, ?, ?, ?)",
        ("panel.other", "text/plain", "x", 1),
    )

    assert SqlLogoStore(db).get() is None
