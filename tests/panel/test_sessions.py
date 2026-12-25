"""The panel's sessions: their stores, ids, CSRF tokens and renewal."""

import re
import sqlite3
from collections.abc import Iterator

import pytest
from tests.fakes.array_cache import ArrayCache
from tests.fakes.databases import connect, random_prefix

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.panel.sessions.cache_session_store import CacheSessionStore
from shieldon.panel.sessions.challenge import Challenge
from shieldon.panel.sessions.in_memory_session_store import InMemorySessionStore
from shieldon.panel.sessions.panel_session import PanelSession
from shieldon.panel.sessions.session_store import SessionStore
from shieldon.panel.sessions.sessions import Sessions
from shieldon.panel.sessions.sign_in import SignIn
from shieldon.panel.sessions.sql_session_store import SqlSessionStore
from shieldon.panel.storage.panel_schema import PanelSchema
from shieldon.storage.sql.database import Database

SECRET = "x" * 40


@pytest.fixture(params=["memory", "sqlite", "cache"])
def store(request: pytest.FixtureRequest) -> Iterator[SessionStore]:
    yield from _stores(request.param)


# A cache drops the ended sessions itself (their TTL), so only these do it as they write.
@pytest.fixture(params=["memory", "sqlite"])
def sweeping_store(request: pytest.FixtureRequest) -> Iterator[SessionStore]:
    yield from _stores(request.param)


def _stores(kind: str) -> Iterator[SessionStore]:
    if kind == "memory":
        yield InMemorySessionStore()
        return

    if kind == "cache":
        yield CacheSessionStore(ArrayCache())
        return

    connection: sqlite3.Connection = connect()
    db = Database(connection, random_prefix())
    PanelSchema(db).create()
    yield SqlSessionStore(db)
    connection.close()


SIGNED = PanelSession("token", 200, SignIn(1, "f" * 64, 100, 90))


def test_keeps_a_session_until_it_expires(store: SessionStore) -> None:
    store.write("key", SIGNED, 100)

    assert store.read("key", 199) == SIGNED
    assert store.read("key", 200) is None
    assert store.read("other", 100) is None


def test_replaces_a_session_and_forgets_it(store: SessionStore) -> None:
    store.write("key", SIGNED, 100)
    guest = PanelSession("token-2", 300)
    store.write("key", guest, 100)

    assert store.read("key", 100) == guest

    store.delete("key")
    store.delete("never")

    assert store.read("key", 100) is None


def test_drops_the_sessions_that_expired_as_it_writes(sweeping_store: SessionStore) -> None:
    sweeping_store.write("old", PanelSession("a", 150), 100)
    sweeping_store.write("new", PanelSession("b", 400), 200)

    # Read before its own expiry, the old one is gone all the same.
    assert sweeping_store.read("old", 120) is None
    assert sweeping_store.read("new", 200) is not None


def test_keeps_a_session_in_a_cache_until_it_ends() -> None:
    cache = ArrayCache()
    store = CacheSessionStore(cache, prefix="app.")
    store.write("key", SIGNED, 100)
    store.write("ended", PanelSession("b", 100), 100)

    (key, ended) = cache.values
    assert re.fullmatch(r"app\.s\.[0-9a-f]{40}", key)
    # The TTL is the session's own; a session already ended is kept a second.
    assert cache.ttls == {key: 100, ended: 1}
    assert "key" not in key
    assert store.read("ended", 100) is None


@pytest.mark.parametrize("stored", [None, 7, "not json", '{"csrf_token": 1}'])
def test_reads_no_session_from_a_cache_entry_it_did_not_write(stored: object) -> None:
    cache = ArrayCache()
    store = CacheSessionStore(cache)
    store.write("key", SIGNED, 100)
    (key,) = cache.values
    cache.values[key] = stored

    assert store.read("key", 100) is None


@pytest.mark.parametrize("prefix", ["a" * 17, "no-dash"])
def test_refuses_a_cache_key_prefix_of_another_form(prefix: str) -> None:
    with pytest.raises(ValueError, match="The cache key prefix must be up to 16"):
        CacheSessionStore(ArrayCache(), prefix)


def test_drops_the_expired_sessions_in_memory_at_most_once_a_minute() -> None:
    store = InMemorySessionStore()
    store.write("old", PanelSession("a", 150), 100)
    store.write("other", PanelSession("b", 400), 159)
    store.write("again", PanelSession("c", 400), 155)

    # Not swept yet, but never read once expired.
    assert len(store) == 3
    assert store.read("old", 150) is None

    store.write("later", PanelSession("d", 400), 160)

    assert len(store) == 3
    assert store.read("old", 100) is None


def test_keeps_a_bounded_number_of_sessions_in_memory_pushing_guests_out_first() -> None:
    store = InMemorySessionStore(limit=3)
    store.write("ada", SIGNED, 100)
    store.write("guest-1", PanelSession("a", 300), 100)
    store.write("guest-2", PanelSession("b", 300), 100)
    store.write("guest-3", PanelSession("c", 300), 100)

    assert len(store) == 3
    assert store.read("guest-1", 100) is None
    assert store.read("ada", 100) == SIGNED

    # Writing a kept session again moves it to the end, and takes no room.
    store.write("guest-2", PanelSession("b", 300), 100)
    store.write("guest-4", PanelSession("d", 300), 100)

    assert store.read("guest-3", 100) is None
    assert store.read("guest-2", 100) is not None

    # A guest who signs in is no longer pushed out as a guest.
    store.write("guest-2", SIGNED, 100)
    store.write("bob", SIGNED, 100)

    assert store.read("guest-4", 100) is None
    assert store.read("guest-2", 100) == SIGNED

    # With no guest left, the signed-in session written longest ago goes.
    store.write("cy", SIGNED, 100)

    assert store.read("ada", 100) is None
    assert len(store) == 3

    store.delete("cy")

    assert len(store) == 2


def test_keeps_at_least_one_session_in_memory() -> None:
    with pytest.raises(ValueError, match=r"^The store keeps at least one session, 0 given\.$"):
        InMemorySessionStore(limit=0)


def test_turns_a_session_into_json_and_back() -> None:
    assert PanelSession.from_json(SIGNED.to_json()) == SIGNED
    guest = PanelSession("t", 5)
    assert PanelSession.from_json(guest.to_json()) == guest
    challenged = PanelSession("t", 5, None, Challenge(1, "f" * 64, 4))
    assert PanelSession.from_json(challenged.to_json()) == challenged
    assert "token" not in repr(SIGNED)


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        "[]",
        '{"csrf_token": 1, "expires_at": 2}',
        '{"csrf_token": "t", "expires_at": true}',
        '{"csrf_token": "t"}',
    ],
)
def test_reads_nothing_from_what_it_did_not_write(text: str) -> None:
    assert PanelSession.from_json(text) is None


@pytest.mark.parametrize(
    "sign_in",
    [
        "[]",
        '{"account_id": "1", "fingerprint": "f", "seen": 1, "confirmed": 1}',
        '{"account_id": 1, "fingerprint": 2, "seen": 1, "confirmed": 1}',
        '{"account_id": 1, "fingerprint": "f", "seen": null, "confirmed": 1}',
        '{"account_id": 1, "fingerprint": "f", "seen": 1}',
    ],
)
def test_drops_a_sign_in_it_cannot_read(sign_in: str) -> None:
    session = PanelSession.from_json(
        f'{{"csrf_token": "t", "expires_at": 9, "sign_in": {sign_in}}}'
    )

    assert session == PanelSession("t", 9)


@pytest.mark.parametrize(
    "challenge",
    [
        "[]",
        '{"account_id": "1", "fingerprint": "f", "at": 1}',
        '{"account_id": 1, "fingerprint": 2, "at": 1}',
        '{"account_id": 1, "fingerprint": "f"}',
    ],
)
def test_drops_a_challenge_it_cannot_read(challenge: str) -> None:
    session = PanelSession.from_json(
        f'{{"csrf_token": "t", "expires_at": 9, "challenge": {challenge}}}'
    )

    assert session == PanelSession("t", 9)


def test_gives_a_session_a_new_csrf_token() -> None:
    renewed = Sessions.new_csrf_token(SIGNED)

    assert renewed.csrf_token != SIGNED.csrf_token
    assert renewed.sign_in == SIGNED.sign_in


def test_starts_a_session_with_random_ids_and_tokens() -> None:
    sessions = Sessions(InMemorySessionStore(), SECRET, FrozenClock(1000))
    first_id, first = sessions.start()
    second_id, second = sessions.start()

    assert re.fullmatch(r"[A-Za-z0-9_-]{43}", first_id)
    assert first_id != second_id
    assert len(first.csrf_token) == 40
    assert first.csrf_token != second.csrf_token
    assert first.expires_at == 1000 + Sessions.LIFETIME
    assert first.sign_in is None
    assert sessions.read(first_id) is None, "not kept until saved"
    token, another = Sessions.new_token(), Sessions.new_token()
    assert token != another


def test_keeps_a_session_under_the_hmac_of_its_id() -> None:
    store = InMemorySessionStore()
    clock = FrozenClock(1000)
    sessions = Sessions(store, SECRET, clock)
    session_id, session = sessions.start()
    kept = sessions.save(session_id, session)

    assert sessions.read(session_id) == kept
    assert store.read(session_id, 1000) is None
    assert Sessions(store, "y" * 40, clock).read(session_id) is None

    clock.advance(Sessions.LIFETIME - 1)
    sessions.save(session_id, kept)
    clock.advance(Sessions.LIFETIME - 1)

    assert sessions.read(session_id) is not None, "each save keeps it for another lifetime"

    clock.advance(1)

    assert sessions.read(session_id) is None


@pytest.mark.parametrize("session_id", [None, "", "short", "a" * 44, "a" * 42 + "!"])
def test_reads_no_session_for_an_id_of_another_form(session_id: str | None) -> None:
    assert Sessions(InMemorySessionStore(), SECRET, FrozenClock(0)).read(session_id) is None


def test_renews_the_id_and_forgets_the_old_one() -> None:
    sessions = Sessions(InMemorySessionStore(), SECRET, FrozenClock(1000))
    old_id, session = sessions.start()
    sessions.save(old_id, session)
    new_id = sessions.renew(old_id, session)

    assert new_id != old_id
    assert sessions.read(old_id) is None
    assert sessions.read(new_id) is not None
    assert sessions.read(new_id).csrf_token == session.csrf_token  # type: ignore[union-attr]

    sessions.end(new_id)

    assert sessions.read(new_id) is None


def test_keeps_a_sql_session_in_the_columns_the_other_ports_use() -> None:
    connection: sqlite3.Connection = connect()
    db = Database(connection, random_prefix())
    PanelSchema(db).create()
    SqlSessionStore(db).write("k" * 64, SIGNED, 150)
    SqlSessionStore(db).write("g" * 64, PanelSession("token", 300), 150)
    table = db.table("panel_sessions", ("panel_sessions",))

    rows = db.rows(f"SELECT id, account_id, last_seen_at, expires_at FROM {table} ORDER BY id")

    assert [tuple(row.values()) for row in rows] == [
        ("g" * 64, None, 150, 300),
        ("k" * 64, 1, 150, 200),
    ]
    connection.close()
