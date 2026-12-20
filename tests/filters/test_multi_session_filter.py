import pytest

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.inspection.filters.multi_session_filter import MultiSessionFilter
from shieldon.inspection.visitor import Visitor
from shieldon.storage.in_memory_counter_store import InMemoryCounterStore


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock(1_728_000_000)


@pytest.fixture
def session_filter(clock: FrozenClock) -> MultiSessionFilter:
    return MultiSessionFilter(InMemoryCounterStore(clock), limit=2, window=600)


def test_lets_a_browser_that_keeps_its_session_through(session_filter: MultiSessionFilter) -> None:
    for _ in range(10):
        assert session_filter.inspect(Visitor("192.0.2.1", session_id="abc")) is None


def test_challenges_a_client_that_opens_a_new_session_on_every_request(
    session_filter: MultiSessionFilter,
) -> None:
    assert session_filter.inspect(Visitor("192.0.2.1", session_id="s1")) is None
    assert session_filter.inspect(Visitor("192.0.2.1", session_id="s2")) is None

    verdict = session_filter.inspect(Visitor("192.0.2.1", session_id="s3"))

    assert verdict is not None
    assert verdict.action is Action.CHALLENGE
    assert verdict.reason is Reason.TOO_MANY_SESSIONS
    # The first sessions keep working.
    assert session_filter.inspect(Visitor("192.0.2.1", session_id="s1")) is None
    # Another client is unaffected.
    assert session_filter.inspect(Visitor("192.0.2.2", session_id="s9")) is None


def test_forgets_sessions_idle_longer_than_the_window(
    session_filter: MultiSessionFilter, clock: FrozenClock
) -> None:
    session_filter.inspect(Visitor("192.0.2.1", session_id="s1"))
    session_filter.inspect(Visitor("192.0.2.1", session_id="s2"))
    clock.advance(601)

    assert session_filter.inspect(Visitor("192.0.2.1", session_id="s3")) is None


def test_ignores_visitors_without_a_session(session_filter: MultiSessionFilter) -> None:
    for _ in range(5):
        assert session_filter.inspect(Visitor("192.0.2.1")) is None
        assert session_filter.inspect(Visitor("192.0.2.1", session_id="")) is None


@pytest.mark.parametrize(("limit", "window"), [(0, 600), (5, 0)])
def test_rejects_a_limit_or_window_below_one(limit: int, window: int) -> None:
    with pytest.raises(ValueError, match="at least"):
        MultiSessionFilter(InMemoryCounterStore(), limit=limit, window=window)


def test_rejects_an_ipv6_prefix_outside_1_to_128() -> None:
    with pytest.raises(ValueError, match="prefix"):
        MultiSessionFilter(InMemoryCounterStore(), ipv6_prefix=129)


def test_starts_the_client_over_after_a_passed_challenge_and_only_that_client(
    session_filter: MultiSessionFilter,
) -> None:
    for session in ("s1", "s2", "s3"):
        session_filter.inspect(Visitor("192.0.2.1", session_id=session))

    session_filter.inspect(Visitor("192.0.2.2", session_id="o1"))
    session_filter.inspect(Visitor("192.0.2.2", session_id="o2"))
    session_filter.reset(Visitor("192.0.2.1"))

    assert session_filter.inspect(Visitor("192.0.2.1", session_id="s3")) is None
    assert session_filter.inspect(Visitor("192.0.2.1", session_id="s4")) is None

    fifth = session_filter.inspect(Visitor("192.0.2.1", session_id="s5"))
    other = session_filter.inspect(Visitor("192.0.2.2", session_id="o3"))

    assert fifth is not None
    assert fifth.reason is Reason.TOO_MANY_SESSIONS
    assert other is not None
    assert other.reason is Reason.TOO_MANY_SESSIONS
