"""AlertThrottleTest.php."""

import pytest

from shieldon.alerts.alert_throttle import AlertThrottle
from shieldon.alerts.invalid_alert_setting import InvalidAlertSetting
from shieldon.alerts.suppressed import Suppressed
from shieldon.clock.frozen_clock import FrozenClock
from shieldon.clock.timestamp import Timestamp
from shieldon.enums.alert_kind import AlertKind
from shieldon.storage.in_memory_counter_store import InMemoryCounterStore


@pytest.fixture
def clock() -> FrozenClock:
    # The start of a 10-minute window.
    return FrozenClock(1_700_000_400)


@pytest.fixture
def counters(clock: FrozenClock) -> InMemoryCounterStore:
    return InMemoryCounterStore(clock)


@pytest.fixture
def throttle(counters: InMemoryCounterStore, clock: FrozenClock) -> AlertThrottle:
    return AlertThrottle(counters, clock)


def test_lets_the_first_alert_of_a_kind_through_per_window_and_holds_back_the_rest(
    throttle: AlertThrottle, clock: FrozenClock
) -> None:
    assert throttle.hit(AlertKind.BAN_ESCALATED).send
    assert not throttle.hit(AlertKind.BAN_ESCALATED).send
    assert throttle.hit(AlertKind.TEMPORARY_BAN).send

    clock.advance(599)

    assert not throttle.hit(AlertKind.BAN_ESCALATED).send


def test_reports_the_held_back_count_once_with_the_first_alert_of_the_next_window(
    throttle: AlertThrottle, clock: FrozenClock
) -> None:
    for _ in range(4):
        throttle.hit(AlertKind.BAN_ESCALATED)

    clock.advance(600)
    decision = throttle.hit(AlertKind.BAN_ESCALATED)

    assert decision.send
    assert decision.summary == Suppressed(
        AlertKind.BAN_ESCALATED, 3, Timestamp.at(1_700_000_400), Timestamp.at(1_700_001_000)
    )
    assert throttle.due([AlertKind.BAN_ESCALATED]) == []


def test_has_no_summary_when_nothing_was_held_back(
    throttle: AlertThrottle, clock: FrozenClock
) -> None:
    throttle.hit(AlertKind.BAN_ESCALATED)
    clock.advance(600)

    assert throttle.hit(AlertKind.BAN_ESCALATED).summary is None
    assert throttle.due([AlertKind.BAN_ESCALATED]) == []


def test_hands_out_a_due_summary_once_across_workers_sharing_the_store(
    throttle: AlertThrottle, counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    throttle.hit(AlertKind.BAN_ESCALATED)
    throttle.hit(AlertKind.BAN_ESCALATED)
    throttle.hit(AlertKind.TEMPORARY_BAN)
    throttle.hit(AlertKind.TEMPORARY_BAN)
    throttle.hit(AlertKind.TEMPORARY_BAN)

    clock.advance(700)
    other_worker = AlertThrottle(counters, clock)
    due = other_worker.due([AlertKind.BAN_ESCALATED, AlertKind.TEMPORARY_BAN, AlertKind.MANUAL_BAN])

    assert [(s.kind, s.count) for s in due] == [
        (AlertKind.BAN_ESCALATED, 1),
        (AlertKind.TEMPORARY_BAN, 2),
    ]
    assert throttle.due([AlertKind.BAN_ESCALATED, AlertKind.TEMPORARY_BAN]) == []
    assert throttle.hit(AlertKind.BAN_ESCALATED).summary is None


def test_lets_only_one_worker_send_the_first_alert_of_a_window(
    throttle: AlertThrottle, counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    other_worker = AlertThrottle(counters, clock)

    assert throttle.hit(AlertKind.MANUAL_BAN).send
    assert not other_worker.hit(AlertKind.MANUAL_BAN).send


def test_still_reports_a_window_whose_summary_is_late(
    throttle: AlertThrottle, clock: FrozenClock
) -> None:
    throttle.hit(AlertKind.BAN_ESCALATED)
    throttle.hit(AlertKind.BAN_ESCALATED)
    throttle.hit(AlertKind.BAN_ESCALATED)
    clock.advance(3 * 600)

    # The scheduled flush skipped two windows; the next one still finds it.
    due = throttle.due([AlertKind.BAN_ESCALATED])

    assert [(s.count, Timestamp.of(s.from_)) for s in due] == [(2, 1_700_000_400)]
    assert throttle.due([AlertKind.BAN_ESCALATED]) == []


def test_sums_several_late_windows_into_one_summary(
    throttle: AlertThrottle, counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    throttle.hit(AlertKind.BAN_ESCALATED)
    throttle.hit(AlertKind.BAN_ESCALATED)
    clock.advance(600)
    # Two bans in the next window, counted directly so that no hit claims
    # the first window's summary.
    key = f"shieldon:alert:default:ban_escalated:600:{1_700_000_400 // 600 + 1}"
    counters.increment(key, 4200)
    counters.increment(key, 4200)
    clock.advance(600)

    due = throttle.due([AlertKind.BAN_ESCALATED])

    assert [(s.count, Timestamp.of(s.from_), Timestamp.of(s.until)) for s in due] == [
        (2, 1_700_000_400, 1_700_001_600)
    ]


def test_reports_late_summaries_with_the_first_alert_of_a_later_window_summed_into_one(
    throttle: AlertThrottle, counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    throttle.hit(AlertKind.TEMPORARY_BAN)
    throttle.hit(AlertKind.TEMPORARY_BAN)
    clock.advance(600)
    # The next window's bans, counted directly so that no hit claims the first window's summary.
    key = f"shieldon:alert:default:temporary_ban:600:{1_700_000_400 // 600 + 1}"
    for _ in range(3):
        counters.increment(key, 4200)
    clock.advance(2 * 600)

    decision = throttle.hit(AlertKind.TEMPORARY_BAN)

    assert decision.send
    assert decision.summary is not None
    assert decision.summary.count == 3
    assert Timestamp.of(decision.summary.from_) == 1_700_000_400
    assert Timestamp.of(decision.summary.until) == 1_700_001_600


def test_drops_a_summary_older_than_the_lookback(
    counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    throttle = AlertThrottle(counters, clock, lookback=2)

    throttle.hit(AlertKind.BAN_ESCALATED)
    throttle.hit(AlertKind.BAN_ESCALATED)
    clock.advance(3 * 600)

    assert throttle.lookback == 2
    assert throttle.due([AlertKind.BAN_ESCALATED]) == []


def test_keeps_the_counts_of_each_scope_apart(
    throttle: AlertThrottle, counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    ops = AlertThrottle(counters, clock, scope="ops")
    security = AlertThrottle(counters, clock, scope="security")

    assert ops.hit(AlertKind.BAN_ESCALATED).send
    assert not ops.hit(AlertKind.BAN_ESCALATED).send
    assert security.hit(AlertKind.BAN_ESCALATED).send
    assert throttle.hit(AlertKind.BAN_ESCALATED).send
    assert security.scope == "security"

    clock.advance(600)

    assert [s.count for s in ops.due([AlertKind.BAN_ESCALATED])] == [1]
    assert security.due([AlertKind.BAN_ESCALATED]) == []
    assert throttle.due([AlertKind.BAN_ESCALATED]) == []


@pytest.mark.parametrize("scope", ["", "a:b"], ids=["empty", "a colon"])
def test_refuses_a_malformed_scope(
    counters: InMemoryCounterStore, clock: FrozenClock, scope: str
) -> None:
    with pytest.raises(
        InvalidAlertSetting,
        match=r'^The alert scope must be made of letters, digits, "_", "-" and "\."\.$',
    ):
        AlertThrottle(counters, clock, scope=scope)


def test_takes_the_window_length_from_its_argument(
    counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    throttle = AlertThrottle(counters, clock, window=60)

    throttle.hit(AlertKind.BAN_ESCALATED)
    throttle.hit(AlertKind.BAN_ESCALATED)
    clock.advance(60)

    assert throttle.window == 60
    assert [s.count for s in throttle.due([AlertKind.BAN_ESCALATED])] == [1]


PHP_INT_MAX = 2**63 - 1


@pytest.mark.parametrize(
    ("arguments", "key", "message"),
    [
        (
            {"window": 0},
            "window",
            "The alert window must last at least one second, 0 given.",
        ),
        (
            {"lookback": 0},
            "lookback",
            "The alert lookback must be from one to 1000 windows, 0 given.",
        ),
        (
            {"lookback": 1001},
            "lookback",
            "The alert lookback must be from one to 1000 windows, 1001 given.",
        ),
        (
            {"window": 31_622_401, "lookback": 1},
            "window",
            "The alert window (31622401 seconds) times the lookback plus one (2) "
            "must not exceed 366 days.",
        ),
        (
            {"window": PHP_INT_MAX, "lookback": 1000},
            "window",
            f"The alert window ({PHP_INT_MAX} seconds) times the lookback plus one (1001) "
            "must not exceed 366 days.",
        ),
        (
            {"scope": "a:b"},
            "scope",
            'The alert scope must be made of letters, digits, "_", "-" and ".".',
        ),
    ],
    ids=[
        "a window shorter than a second",
        "no lookback",
        "too long a lookback",
        "counts kept too long",
        "a window that would overflow",
        "a malformed scope",
    ],
)
def test_refuses_a_window_or_lookback_out_of_bounds_naming_the_setting(
    counters: InMemoryCounterStore,
    clock: FrozenClock,
    arguments: dict[str, int | str],
    key: str,
    message: str,
) -> None:
    window = arguments.get("window", AlertThrottle.DEFAULT_WINDOW)
    lookback = arguments.get("lookback", AlertThrottle.DEFAULT_LOOKBACK)
    scope = arguments.get("scope", AlertThrottle.DEFAULT_SCOPE)
    assert isinstance(window, int)
    assert isinstance(lookback, int)
    assert isinstance(scope, str)

    with pytest.raises(InvalidAlertSetting) as raised:
        AlertThrottle(counters, clock, window, lookback, scope)

    assert raised.value.key == key
    assert str(raised.value) == message


def test_accepts_the_longest_lookback_and_span(
    counters: InMemoryCounterStore, clock: FrozenClock
) -> None:
    longest = AlertThrottle(counters, clock, window=60, lookback=AlertThrottle.MAX_LOOKBACK)
    widest = AlertThrottle(counters, clock, window=AlertThrottle.MAX_SPAN // 2, lookback=1)

    assert longest.hit(AlertKind.BAN_ESCALATED).send
    assert widest.hit(AlertKind.BAN_ESCALATED).send


# -- Python only -------------------------------------------------------------


def test_refuses_a_summary_of_nothing() -> None:
    with pytest.raises(
        ValueError, match=r"^A summary counts at least one alert held back, 0 given\.$"
    ):
        Suppressed(AlertKind.BAN_ESCALATED, 0, Timestamp.at(0), Timestamp.at(600))
