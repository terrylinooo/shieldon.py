"""ResetCountersTest.php: an administrator starts the counts of an address over."""

import pytest
from tests.fakes.recording_dispatcher import RecordingDispatcher

from shieldon.actions.reset_counters import ResetCounters
from shieldon.clock.frozen_clock import FrozenClock
from shieldon.enums.action import Action
from shieldon.events.counters_reset import CountersReset
from shieldon.firewall import Firewall
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.filters.multi_session_filter import MultiSessionFilter
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.visitor import Visitor
from shieldon.storage.in_memory_counter_store import InMemoryCounterStore


def test_starts_the_counts_of_an_address_over_sessions_included_and_leaves_other_addresses_alone() -> (  # noqa: E501
    None
):
    clock = FrozenClock(1_728_000_000)
    counters = InMemoryCounterStore(clock)
    pipeline = InspectionPipeline(
        [MultiSessionFilter(counters, limit=1), FrequencyFilter(counters, clock, per_minute=2)]
    )
    firewall = Firewall(pipeline, clock=clock)
    events = RecordingDispatcher()

    def visit(ip: str, session: str = "s1") -> Action:
        return firewall.inspect(Visitor(ip, session_id=session)).action

    for _ in range(3):
        visit("192.0.2.1")
    for _ in range(3):
        visit("192.0.2.2")

    assert visit("192.0.2.1", "s2") is Action.CHALLENGE

    ResetCounters(pipeline, events)("192.0.2.1")

    assert visit("192.0.2.1", "s2") is Action.ALLOW
    assert visit("192.0.2.2") is Action.CHALLENGE
    assert events.events == [CountersReset("192.0.2.1")]


def test_refuses_an_invalid_address() -> None:
    with pytest.raises(ValueError):  # noqa: PT011 -- PHP checks the class alone
        ResetCounters(InspectionPipeline())("example.com")


def test_resets_without_a_dispatcher() -> None:
    ResetCounters(InspectionPipeline())("192.0.2.1")
