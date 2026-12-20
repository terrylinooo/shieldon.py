import dataclasses
from datetime import UTC, datetime, timedelta, timezone

import pytest

from shieldon.clock.timestamp import Timestamp
from shieldon.enums.reason import Reason
from shieldon.enums.rule_type import RuleType
from shieldon.rules.escalation import Escalation
from shieldon.rules.rule import Rule


def test_keeps_the_address_in_canonical_form_and_times_to_the_second() -> None:
    created = datetime(2026, 1, 1, 10, 0, 0, 750_000, tzinfo=timezone(timedelta(hours=8)))
    rule = Rule("2001:DB8:0:0::1", RuleType.DENY, Reason.MANUAL_BAN, created)

    assert rule.ip == "2001:db8::1"
    assert rule.created_at == datetime(2026, 1, 1, 2, tzinfo=UTC)
    assert Rule.allow("::ffff:192.0.2.1", Timestamp.at(0)).ip == "192.0.2.1"


def test_rejects_an_invalid_rule() -> None:
    with pytest.raises(ValueError, match=r'^"example\.com" is not a valid IP address\.$'):
        Rule.allow("example.com", Timestamp.at(0))
    with pytest.raises(ValueError, match=r"^A rule must expire after it is created\.$"):
        Rule.temporary_deny("192.0.2.1", Reason.MANUAL_BAN, Timestamp.at(10), Timestamp.at(10))
    with pytest.raises(ValueError, match=r"^Attempts cannot be negative, -1 given\.$"):
        Rule("192.0.2.1", RuleType.DENY, Reason.MANUAL_BAN, Timestamp.at(0), None, -1)


def test_is_active_until_the_second_it_expires() -> None:
    rule = Rule.temporary_deny(
        "192.0.2.1", Reason.MINUTELY_LIMIT, Timestamp.at(0), Timestamp.at(60)
    )

    assert rule.is_active_at(Timestamp.at(59))
    assert not rule.is_active_at(Timestamp.at(60))
    assert rule.seconds_left(Timestamp.at(15)) == 45
    assert rule.seconds_left(Timestamp.at(90)) == 1
    assert (
        Rule.deny("192.0.2.1", Reason.MANUAL_BAN, Timestamp.at(0)).seconds_left(Timestamp.at(5))
        is None
    )
    assert Rule.deny("192.0.2.1", Reason.MANUAL_BAN, Timestamp.at(0)).is_active_at(
        Timestamp.at(10**9)
    )


def test_escalates_to_a_permanent_ban_for_the_same_reason() -> None:
    rule = Rule(
        "192.0.2.1",
        RuleType.TEMPORARY_DENY,
        Reason.DAILY_LIMIT,
        Timestamp.at(0),
        Timestamp.at(60),
        9,
        Timestamp.at(20),
    )

    assert rule.escalated(Timestamp.at(21)) == Rule(
        "192.0.2.1", RuleType.DENY, Reason.DAILY_LIMIT, Timestamp.at(21), None, 0, Timestamp.at(21)
    )


@pytest.mark.parametrize(
    ("last", "now", "attempts"),
    [
        pytest.param(None, 5, 4, id="quick after creation: counted"),
        pytest.param(10, 15, 4, id="quick after the last attempt: counted"),
        pytest.param(10, 20, 3, id="in between: kept"),
        pytest.param(10, 41, 0, id="long after: reset"),
    ],
)
def test_counts_an_attempt_as_the_repository_does(
    last: int | None, now: int, attempts: int
) -> None:
    rule = Rule(
        "192.0.2.1",
        RuleType.TEMPORARY_DENY,
        Reason.DAILY_LIMIT,
        Timestamp.at(0),
        Timestamp.at(3600),
        3,
        Timestamp.nullable(last),
    )

    after = rule.after_attempt(Timestamp.at(now), within=5, reset_after=30)

    assert after.attempts == attempts
    assert after.last_attempt_at == Timestamp.at(now)
    assert dataclasses.replace(after, attempts=3, last_attempt_at=rule.last_attempt_at) == rule


@pytest.mark.parametrize(
    ("attempts", "within", "reset_after"),
    [(0, 5, 1800), (10, 0, 1800), (10, 5, 0), (10, 60, 30)],
)
def test_validates_escalation_settings(attempts: int, within: int, reset_after: int) -> None:
    with pytest.raises(ValueError, match=r"^Escalation "):
        Escalation(attempts, within, reset_after)


def test_escalates_after_ten_quick_attempts_by_default_as_2x_did() -> None:
    assert Escalation() == Escalation(attempts=10, within=5, reset_after=1800)
