"""The LogRepository contract (tests/Contracts/LogRepositoryContract.php).

Run against every store. A test class inherits it and provides the
fixture ``logs`` (the LogRepository).
"""

from collections.abc import Iterable
from datetime import datetime

from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.log_repository import LogRepository
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.logs.log_entry import LogEntry
from shieldon.logs.log_query import LogQuery


def at(offset: int = 0) -> datetime:
    return Timestamp.at(1_700_000_000 + offset)


def entry(
    ip: str,
    offset: int,
    action: Action = Action.CHALLENGE,
    reason: Reason | None = Reason.MINUTELY_LIMIT,
) -> LogEntry:
    return LogEntry(ip, action, reason, at(offset), "detail", "GET", "/page", "Mozilla/5.0")


def without_ids(entries: Iterable[LogEntry]) -> list[tuple[str, int, Action]]:
    return [(e.ip, Timestamp.of(e.occurred_at), e.action) for e in entries]


class LogRepositoryContract:
    def test_reads_nothing_from_an_empty_log(self, logs: LogRepository) -> None:
        assert logs.query(LogQuery()) == []
        assert logs.count(LogQuery()) == 0

    def test_stores_an_entry_exactly_as_given_and_assigns_it_an_id(
        self, logs: LogRepository
    ) -> None:
        stored = LogEntry(
            "2001:db8::1",
            Action.DENY,
            Reason.USER_AGENT_DENIED,
            at(),
            'matched "Ahrefs"',
            "post",
            "/search?q=日本語",
            "AhrefsBot/7.0 (+http://ahrefs.com/robot/)",
        )
        logs.append(stored)
        logs.append(LogEntry("192.0.2.1", Action.ALLOW, None, at()))

        second, first = logs.query(LogQuery())

        assert first.id is not None
        assert second.id is not None
        assert first == stored.with_id(first.id)
        assert first.method == "POST"
        assert second.reason is None
        assert second.detail is None
        assert second.id > first.id

    def test_stores_visitor_controlled_text_that_is_too_long_or_not_utf_8(
        self, logs: LogRepository
    ) -> None:
        logs.append(
            LogEntry(
                "192.0.2.1",
                Action.DENY,
                Reason.HEADER_DENIED,
                at(),
                "d" * 300,
                "GET",
                "/" + "p" * 3000,
                # "bad \xC3\x28 bytes" as surrogateescape reads it.
                "bad \udcc3( bytes " + "é" * 400,
            )
        )

        (stored,) = logs.query(LogQuery())

        assert stored.detail is not None
        assert len(stored.detail.encode()) == LogEntry.MAX_DETAIL
        assert len(stored.path.encode()) == LogEntry.MAX_PATH
        assert len(stored.user_agent.encode()) <= LogEntry.MAX_USER_AGENT
        assert stored.user_agent.startswith("bad �( bytes é")

    def test_reads_entries_newest_first_and_pages_through_them(self, logs: LogRepository) -> None:
        logs.append(entry("192.0.2.1", 0))
        logs.append(entry("192.0.2.2", 10))
        logs.append(entry("192.0.2.3", 10))
        logs.append(entry("192.0.2.4", 5))

        assert without_ids(logs.query(LogQuery())) == [
            ("192.0.2.3", 1_700_000_010, Action.CHALLENGE),
            ("192.0.2.2", 1_700_000_010, Action.CHALLENGE),
            ("192.0.2.4", 1_700_000_005, Action.CHALLENGE),
            ("192.0.2.1", 1_700_000_000, Action.CHALLENGE),
        ]
        assert without_ids(logs.query(LogQuery(limit=2, offset=1))) == [
            ("192.0.2.2", 1_700_000_010, Action.CHALLENGE),
            ("192.0.2.4", 1_700_000_005, Action.CHALLENGE),
        ]
        assert logs.count(LogQuery(limit=1)) == 4

    def test_filters_by_address_action_reason_and_time(self, logs: LogRepository) -> None:
        logs.append(entry("192.0.2.1", 0))
        logs.append(entry("192.0.2.1", 10, Action.DENY, Reason.IP_DENIED))
        logs.append(entry("2001:db8::1", 20, Action.QUEUE, Reason.ONLINE_LIMIT_REACHED))
        logs.append(entry("192.0.2.2", 30, Action.CHALLENGE, Reason.DAILY_LIMIT))

        cases = [
            (
                LogQuery(ip="192.0.2.1"),
                [
                    ("192.0.2.1", 1_700_000_010, Action.DENY),
                    ("192.0.2.1", 1_700_000_000, Action.CHALLENGE),
                ],
            ),
            (LogQuery(ip="2001:DB8:0::1"), [("2001:db8::1", 1_700_000_020, Action.QUEUE)]),
            (
                LogQuery(action=Action.CHALLENGE),
                [
                    ("192.0.2.2", 1_700_000_030, Action.CHALLENGE),
                    ("192.0.2.1", 1_700_000_000, Action.CHALLENGE),
                ],
            ),
            (LogQuery(reason=Reason.IP_DENIED), [("192.0.2.1", 1_700_000_010, Action.DENY)]),
            (
                LogQuery(since=at(10), until=at(30)),
                [
                    ("2001:db8::1", 1_700_000_020, Action.QUEUE),
                    ("192.0.2.1", 1_700_000_010, Action.DENY),
                ],
            ),
            (LogQuery(ip="192.0.2.1", action=Action.CHALLENGE, since=at(1)), []),
        ]

        for query, expected in cases:
            assert without_ids(logs.query(query)) == expected
            assert logs.count(query) == len(expected)

    def test_prunes_entries_older_than_a_cutoff(self, logs: LogRepository) -> None:
        logs.append(entry("192.0.2.1", -10))
        logs.append(entry("192.0.2.2", -1))
        logs.append(entry("192.0.2.3", 0))

        assert logs.prune(at()) == 2
        assert logs.prune(at()) == 0
        assert without_ids(logs.query(LogQuery())) == [
            ("192.0.2.3", 1_700_000_000, Action.CHALLENGE)
        ]
