"""Every AuditLog keeps the panel's audit log alike: in memory and in SQL."""

import sqlite3
from collections.abc import Iterator

import pytest
from tests.fakes.databases import connect, random_prefix

from shieldon.enums.audit_actor_type import AuditActorType
from shieldon.enums.audit_event import AuditEvent
from shieldon.panel.audit.audit_query import AuditQuery
from shieldon.panel.audit.audit_record import AuditActor, AuditRecord
from shieldon.panel.audit.audit_values import actor_type, decode
from shieldon.panel.audit.in_memory_audit_log import InMemoryAuditLog
from shieldon.panel.audit.panel_audit import AuditLog, NoAudit
from shieldon.panel.audit.sql_audit_log import SqlAuditLog
from shieldon.panel.storage.panel_schema import PanelSchema
from shieldon.storage.sql.database import Database

ADA = AuditActor(AuditActorType.ACCOUNT, "1", "Ada Lovelace")
BOB = AuditActor(AuditActorType.ACCOUNT, "2", "Bob 100%_off!")


def record(
    event: AuditEvent = AuditEvent.LOGIN,
    actor: AuditActor = ADA,
    at: int = 1000,
    target: str | None = None,
    after: dict[str, object] | None = None,
) -> AuditRecord:
    return AuditRecord(
        event=event,
        actor=actor,
        target=target,
        ip="127.0.0.1",
        user_agent="Tests",
        at=at,
        after=after,
    )


@pytest.fixture
def connection() -> Iterator[sqlite3.Connection]:
    opened = connect()
    yield opened
    opened.close()


@pytest.fixture(params=["memory", "sqlite"])
def log(request: pytest.FixtureRequest, connection: sqlite3.Connection) -> Iterator[AuditLog]:
    if request.param == "memory":
        yield InMemoryAuditLog()
        return

    db = Database(connection, random_prefix())
    schema = PanelSchema(db)
    schema.create()
    yield SqlAuditLog(db)
    schema.drop()


def test_gives_each_entry_the_next_id_and_keeps_it_as_recorded(log: AuditLog) -> None:
    log.record(record(target="x" * 300, after={"role": "admin", "nested": {"a": [1, 2]}}))
    log.record(record(AuditEvent.LOGOUT, at=2000))

    first, second = reversed(log.query(AuditQuery()))

    assert (first.id, second.id) == (1, 2)
    assert first.actor == ADA
    assert first.event == "session.login"
    assert first.resource == "session"
    assert first.target == "x" * 255
    assert first.before is None
    assert first.after == {"role": "admin", "nested": {"a": [1, 2]}}
    assert (first.ip, first.user_agent, first.created_at) == ("127.0.0.1", "Tests", 1000)


def test_gives_the_newest_first_by_time_then_by_id_a_page_at_a_time(log: AuditLog) -> None:
    for at in (3000, 1000, 3000, 2000):
        log.record(record(at=at))

    assert [entry.id for entry in log.query(AuditQuery())] == [3, 1, 4, 2]
    assert [entry.id for entry in log.query(AuditQuery(limit=2, offset=1))] == [1, 4]
    assert log.count(AuditQuery(limit=1)) == 4


def test_filters_by_part_of_the_actor_s_name_in_any_case(log: AuditLog) -> None:
    log.record(record(actor=ADA))
    log.record(record(actor=BOB))

    assert [entry.actor.name for entry in log.query(AuditQuery(actor="LOVE"))] == ["Ada Lovelace"]
    # LIKE's wild cards and its escape character match only themselves.
    assert log.count(AuditQuery(actor="100%_off!")) == 1
    assert log.count(AuditQuery(actor="%")) == 1
    assert log.count(AuditQuery(actor="_")) == 1
    assert log.count(AuditQuery(actor="")) == 2


def test_filters_by_a_name_beyond_ascii_in_any_case(log: AuditLog) -> None:
    # SQLite's own LOWER() folds ASCII letters only.
    log.record(record(actor=AuditActor(AuditActorType.ACCOUNT, "3", "ÁDA Ýmir")))

    assert log.count(AuditQuery(actor="áda")) == 1
    assert log.count(AuditQuery(actor="ÝMIR")) == 1
    assert log.count(AuditQuery(actor="ada")) == 0


def test_filters_by_resource_event_and_time(log: AuditLog) -> None:
    log.record(record(AuditEvent.LOGIN, at=1000))
    log.record(record(AuditEvent.RULE_CREATED, at=2000))
    log.record(record(AuditEvent.RULE_DELETED, at=3000))

    assert log.count(AuditQuery(resource="rules")) == 2
    assert log.count(AuditQuery(event="rules.delete")) == 1
    assert log.count(AuditQuery(resource="rules", event="session.login")) == 0
    assert [entry.id for entry in log.query(AuditQuery(since=2000))] == [3, 2]
    assert [entry.id for entry in log.query(AuditQuery(until=2000))] == [1]


def test_prunes_the_entries_older_than_a_time(log: AuditLog) -> None:
    for at in (1000, 2000, 3000):
        log.record(record(at=at))

    assert log.prune(2000) == 1
    assert log.prune(2000) == 0
    assert [entry.id for entry in log.query(AuditQuery())] == [3, 2]


def test_keeps_the_last_entries_up_to_its_limit_in_memory() -> None:
    log = InMemoryAuditLog(limit=2)

    for at in (1000, 2000, 3000):
        log.record(record(at=at))

    assert [entry.id for entry in log.query(AuditQuery())] == [3, 2]
    assert log.prune(2500) == 1
    log.record(record(at=4000))
    log.record(record(at=5000))
    assert [entry.id for entry in log.query(AuditQuery())] == [5, 4]
    assert InMemoryAuditLog.DEFAULT_LIMIT == 10_000

    with pytest.raises(ValueError, match="at least one entry, 0 given"):
        InMemoryAuditLog(limit=0)


def test_keeps_the_sql_audit_in_the_columns_the_other_ports_use(
    connection: sqlite3.Connection,
) -> None:
    db = Database(connection, random_prefix())
    PanelSchema(db).create()
    SqlAuditLog(db).record(record(after={"a": 1}))
    table = db.table("panel_audit", ("panel_audit",))

    # The columns of shieldon.go's and shieldon.js's panel_audit, so a
    # database the ports share holds one table each of them writes.
    rows = db.rows(
        "SELECT id, actor_type, actor_id, actor_name, event, resource, target,"
        f" before_json, after_json, ip, user_agent, created_at FROM {table}"
    )

    assert [tuple(row.values()) for row in rows] == [
        (1, "account", "1", "Ada Lovelace", "session.login", "session", None,
         None, '{"a":1}', "127.0.0.1", "Tests", 1000),
    ]  # fmt: skip
    assert [str(row["name"]) for row in db.rows(f"PRAGMA table_info({table})")] == [
        "id", "actor_type", "actor_id", "actor_name", "event", "resource", "target",
        "before_json", "after_json", "ip", "user_agent", "created_at",
    ]  # fmt: skip


def test_reads_a_value_this_version_did_not_write() -> None:
    assert decode(None) is None
    assert decode("not json") is None
    assert decode("[1, 2]") is None
    assert decode('{"a": 1}') == {"a": 1}
    assert actor_type("api_key") is AuditActorType.API_KEY
    assert actor_type("robot") is AuditActorType.GUEST


def test_keeps_nothing_without_an_audit_log() -> None:
    log = NoAudit()
    log.record(record())

    assert log.query(AuditQuery()) == []
    assert log.count(AuditQuery()) == 0
    assert log.prune(1) == 0
