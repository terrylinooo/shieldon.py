"""LogEntryTest.php."""

import pickle
from datetime import UTC, datetime

import pytest

from shieldon.clock.timestamp import Timestamp
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.logs.log_entry import LogEntry
from shieldon.logs.log_query import LogQuery


def test_records_a_verdict_without_the_session_id() -> None:
    visitor = Visitor(
        "::ffff:192.0.2.1", "curl/8.0", session_id="secret", method="delete", path="/admin"
    )
    entry = LogEntry.from_verdict(
        visitor, Verdict.deny(Reason.USER_AGENT_DENIED, "curl"), Timestamp.at(5)
    )

    assert entry.ip == "192.0.2.1"
    assert entry.action is Action.DENY
    assert entry.reason is Reason.USER_AGENT_DENIED
    assert entry.detail == "curl"
    assert entry.method == "DELETE"
    assert entry.path == "/admin"
    assert entry.user_agent == "curl/8.0"
    assert entry.id is None
    assert b"secret" not in pickle.dumps(entry)
    assert "secret" not in repr(entry)


def test_cuts_long_text_without_splitting_a_character() -> None:
    entry = LogEntry("192.0.2.1", Action.DENY, None, Timestamp.at(0), user_agent="a" + "é" * 400)

    assert len(entry.user_agent.encode()) == 511


def test_replaces_invalid_utf_8_and_keeps_the_rest_of_the_text() -> None:
    # "/a&b<\xFF>\"é'" as surrogateescape reads it.
    entry = LogEntry("192.0.2.1", Action.DENY, None, Timestamp.at(0), path="/a&b<\udcff>\"é'")

    assert entry.path == "/a&b<�>\"é'"


def test_rejects_an_invalid_address() -> None:
    with pytest.raises(ValueError, match=r'^"nope" is not a valid IP address\.$'):
        LogEntry("nope", Action.DENY, None, Timestamp.at(0))


def test_validates_a_query() -> None:
    with pytest.raises(ValueError, match=r'^"nope" is not a valid IP address\.$'):
        LogQuery(ip="nope")
    with pytest.raises(ValueError, match=r"^The limit must be between 1 and 1000, 0 given\.$"):
        LogQuery(limit=0)
    with pytest.raises(ValueError, match=r"^The limit must be between 1 and 1000, 1001 given\.$"):
        LogQuery(limit=1001)
    with pytest.raises(ValueError, match=r"^The offset cannot be negative, -1 given\.$"):
        LogQuery(offset=-1)


def test_keeps_query_times_to_the_second() -> None:
    query = LogQuery(ip="2001:DB8::1", since=datetime.fromtimestamp(10.9, UTC))

    assert query.ip == "2001:db8::1"
    assert query.since == Timestamp.at(10)


# -- Python only -------------------------------------------------------------


@pytest.mark.parametrize(
    ("given", "kept"),
    [
        # A truncated three-byte sequence is one invalid subpart, as in PHP.
        ("a\udce2\udc82b", "a�b"),
        ("\udcff\udcfe", "��"),
        # A lone surrogate that stands for no byte.
        ("x\ud800y", "x�y"),
    ],
)
def test_replaces_each_invalid_sequence_with_one_replacement_character(
    given: str, kept: str
) -> None:
    assert LogEntry("192.0.2.1", Action.DENY, None, Timestamp.at(0), path=given).path == kept


def test_keeps_its_fields_when_given_an_id() -> None:
    entry = LogEntry("192.0.2.1", Action.QUEUE, Reason.ONLINE_LIMIT_REACHED, Timestamp.at(9), "d")

    assert entry.with_id(3) == LogEntry(
        "192.0.2.1", Action.QUEUE, Reason.ONLINE_LIMIT_REACHED, Timestamp.at(9), "d", id=3
    )
