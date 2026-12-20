import pytest

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.inspection.filters.referer_filter import RefererFilter
from shieldon.inspection.visitor import Visitor
from shieldon.storage.in_memory_counter_store import InMemoryCounterStore


@pytest.fixture
def referer_filter() -> RefererFilter:
    clock = FrozenClock(1_728_000_000)
    return RefererFilter(InMemoryCounterStore(clock), clock, limit=2, window=3600)


def test_passes_requests_with_a_referer_without_counting_them(
    referer_filter: RefererFilter,
) -> None:
    for _ in range(10):
        visitor = Visitor("192.0.2.1", headers={"Referer": "https://example.com/"})
        assert referer_filter.inspect(visitor) is None


def test_challenges_a_client_that_keeps_arriving_without_a_referer(
    referer_filter: RefererFilter,
) -> None:
    assert referer_filter.inspect(Visitor("192.0.2.1")) is None
    assert referer_filter.inspect(Visitor("192.0.2.1", headers={"Referer": " "})) is None

    verdict = referer_filter.inspect(Visitor("192.0.2.1"))

    assert verdict is not None
    assert verdict.action is Action.CHALLENGE
    assert verdict.reason is Reason.MISSING_REFERER
    assert verdict.context["retry_after"] == 3600
    assert referer_filter.inspect(Visitor("192.0.2.2")) is None


@pytest.mark.parametrize(("limit", "window", "prefix"), [(0, 3600, 64), (2, 0, 64), (2, 3600, 0)])
def test_rejects_a_limit_below_one(limit: int, window: int, prefix: int) -> None:
    with pytest.raises(ValueError, match=r"at least|prefix"):
        RefererFilter(InMemoryCounterStore(), FrozenClock(), limit, window, prefix)


def test_starts_the_count_of_the_client_over_when_reset(referer_filter: RefererFilter) -> None:
    for _ in range(3):
        referer_filter.inspect(Visitor("192.0.2.1"))

    referer_filter.reset(Visitor("192.0.2.1"))
    verdicts = [referer_filter.inspect(Visitor("192.0.2.1")) for _ in range(3)]

    assert verdicts[:2] == [None, None]
    assert verdicts[2] is not None
    assert verdicts[2].action is Action.CHALLENGE
