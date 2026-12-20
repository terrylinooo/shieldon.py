"""Interim tests for InspectionPipeline.

Its PHP cases are in FirewallTest.php (tests/test_firewall.py).
"""

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.inspection.filters.referer_filter import RefererFilter
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.storage.in_memory_counter_store import InMemoryCounterStore


class Recording:
    """A plain stage that records the visitors it sees."""

    def __init__(self) -> None:
        self.seen: list[str] = []

    def inspect(self, visitor: Visitor) -> Verdict | None:
        self.seen.append(visitor.ip)
        return None


def test_allows_a_visitor_every_stage_passes_undecided() -> None:
    recording = Recording()
    verdict = InspectionPipeline([recording, IpRule()]).inspect(Visitor("192.0.2.1"))

    assert verdict == Verdict.undecided_allow()
    assert recording.seen == ["192.0.2.1"]
    assert InspectionPipeline().inspect(Visitor("192.0.2.1")).undecided


def test_stops_at_the_first_stage_with_a_verdict() -> None:
    recording = Recording()
    verdict = InspectionPipeline([IpRule(deny=["192.0.2.1"]), recording]).inspect(
        Visitor("192.0.2.1")
    )

    assert verdict.action is Action.DENY
    assert verdict.reason is Reason.IP_DENIED
    assert recording.seen == []


def test_resets_only_the_stages_that_keep_counts() -> None:
    clock = FrozenClock(1_728_000_000)
    referer = RefererFilter(InMemoryCounterStore(clock), clock, limit=1)
    pipeline = InspectionPipeline([Recording(), referer])
    pipeline.inspect(Visitor("192.0.2.1"))

    assert pipeline.inspect(Visitor("192.0.2.1")).action is Action.CHALLENGE

    pipeline.reset(Visitor("192.0.2.1"))

    assert pipeline.inspect(Visitor("192.0.2.1")).undecided


class WithOwnReset:
    """A plain stage with a reset() of its own that has nothing to do with visitors."""

    def __init__(self) -> None:
        self.cache = {"warm": True}

    def inspect(self, visitor: Visitor) -> Verdict | None:
        return None

    def reset(self) -> None:
        self.cache.clear()


def test_does_not_reset_a_stage_that_only_has_a_reset_method() -> None:
    stage = WithOwnReset()
    pipeline = InspectionPipeline([stage])

    pipeline.reset(Visitor("192.0.2.1"))

    assert stage.cache == {"warm": True}
