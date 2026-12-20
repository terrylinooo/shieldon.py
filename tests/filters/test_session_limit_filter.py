import pytest

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.inspection.filters.session_limit_filter import SessionLimitFilter
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.storage.in_memory_counter_store import InMemoryCounterStore


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock(1_728_000_000)


@pytest.fixture
def limit_filter(clock: FrozenClock) -> SessionLimitFilter:
    return SessionLimitFilter(InMemoryCounterStore(clock), limit=2, period=300)


def online(limit_filter: SessionLimitFilter, session: str) -> Verdict | None:
    return limit_filter.inspect(Visitor("192.0.2.1", session_id=session))


def test_admits_exactly_the_limit_and_queues_the_rest_in_order(
    limit_filter: SessionLimitFilter,
) -> None:
    assert online(limit_filter, "a") is None
    assert online(limit_filter, "b") is None

    c = online(limit_filter, "c")
    d = online(limit_filter, "d")

    assert c is not None
    assert c.action is Action.QUEUE
    assert c.reason is Reason.ONLINE_LIMIT_REACHED
    assert c.context == {"position": 1, "limit": 2}
    assert list(c.context) == ["position", "limit"]
    assert d is not None
    assert d.context["position"] == 2
    # Admitted visitors stay admitted.
    assert online(limit_filter, "a") is None


def test_moves_queued_visitors_up_as_online_visitors_leave(
    limit_filter: SessionLimitFilter, clock: FrozenClock
) -> None:
    online(limit_filter, "a")
    clock.advance(100)
    online(limit_filter, "b")
    online(limit_filter, "c")

    # "a" has been idle for longer than the period; "b" and "c" are active.
    clock.advance(201)
    online(limit_filter, "b")

    assert online(limit_filter, "c") is None


def test_identifies_visitors_without_a_session_by_ip(clock: FrozenClock) -> None:
    limit_filter = SessionLimitFilter(InMemoryCounterStore(clock), limit=1)

    assert limit_filter.inspect(Visitor("192.0.2.1")) is None
    assert limit_filter.inspect(Visitor("192.0.2.1")) is None

    queued = limit_filter.inspect(Visitor("192.0.2.2"))
    assert queued is not None
    assert queued.action is Action.QUEUE


def test_counts_an_ipv6_64_without_a_session_as_one_visitor(clock: FrozenClock) -> None:
    limit_filter = SessionLimitFilter(InMemoryCounterStore(clock), limit=1)
    per_address = SessionLimitFilter(InMemoryCounterStore(clock), limit=1, ipv6_prefix=128)

    assert limit_filter.inspect(Visitor("2001:db8:1:2::a")) is None
    assert limit_filter.inspect(Visitor("2001:db8:1:2::b")) is None

    other_network = limit_filter.inspect(Visitor("2001:db8:1:3::a"))
    assert other_network is not None
    assert other_network.action is Action.QUEUE
    assert per_address.inspect(Visitor("2001:db8:1:2::a")) is None

    other_address = per_address.inspect(Visitor("2001:db8:1:2::b"))
    assert other_address is not None
    assert other_address.action is Action.QUEUE


@pytest.mark.parametrize(("limit", "period"), [(0, 300), (10, 0)])
def test_rejects_a_limit_or_period_below_one(limit: int, period: int) -> None:
    with pytest.raises(ValueError, match="at least"):
        SessionLimitFilter(InMemoryCounterStore(), limit, period)


def test_rejects_an_ipv6_prefix_outside_1_to_128() -> None:
    with pytest.raises(ValueError, match="prefix"):
        SessionLimitFilter(InMemoryCounterStore(), ipv6_prefix=0)
