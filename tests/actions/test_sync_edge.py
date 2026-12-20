"""SyncEdgeTest.php: push the bans to the edge firewalls and keep what each run did."""

from dataclasses import dataclass

import pytest
from tests.fakes.fake_edge import FakeEdge
from tests.fakes.recording_dispatcher import RecordingDispatcher

from shieldon.actions.sync_edge import SyncEdge
from shieldon.clock.frozen_clock import FrozenClock
from shieldon.edge.desired_blocklist import DesiredBlocklist
from shieldon.edge.edge_sync import EdgeSync
from shieldon.edge.edge_sync_failed import EdgeSyncFailed
from shieldon.edge.edge_sync_result import EdgeSyncResult
from shieldon.enums.reason import Reason
from shieldon.events.edge_synced import EdgeSynced
from shieldon.rules.rule import Rule
from shieldon.storage.in_memory_edge_state_repository import InMemoryEdgeStateRepository
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository


@dataclass
class Context:
    clock: FrozenClock
    rules: InMemoryRuleRepository
    state: InMemoryEdgeStateRepository
    events: RecordingDispatcher
    edge: FakeEdge


@pytest.fixture
def ctx() -> Context:
    clock = FrozenClock(1_765_000_000)
    rules = InMemoryRuleRepository(clock)
    rules.save(Rule.deny("1.1.1.7", Reason.MANUAL_BAN, clock.now()))
    edge = FakeEdge()
    edge.seed(["9.9.9.9"])

    return Context(clock, rules, InMemoryEdgeStateRepository(), RecordingDispatcher(), edge)


def test_syncs_records_each_run_and_dispatches_edge_synced(ctx: Context) -> None:
    ctx.state.record(EdgeSyncResult("old", "Gone", False, held=["1.1.1.7/32"]), ctx.clock.now())
    sync = SyncEdge(
        EdgeSync(DesiredBlocklist(ctx.rules), {"main": ctx.edge}),
        ctx.state,
        ctx.clock,
        ctx.events,
    )

    results = sync()

    assert results["main"].added == 1
    assert results["main"].held == ("1.1.1.7/32",)
    assert ctx.edge.cidrs() == ["1.1.1.7/32"]
    assert len(ctx.state.syncs()) == 1
    assert ctx.state.syncs()[0].name == "main"
    assert ctx.state.syncs()[0].synced_at == ctx.clock.now()
    assert ctx.state.holders(["1.1.1.7/32"]) == {"1.1.1.7/32": ["main"]}
    assert len(ctx.events.events) == 1
    event = ctx.events.events[0]
    assert isinstance(event, EdgeSynced)
    assert dict(event.results) == results
    assert event.dry_run is False
    assert event.succeeded()


def test_reports_providers_whose_settings_could_not_be_built_and_records_them(
    ctx: Context,
) -> None:
    sync = SyncEdge(
        EdgeSync(DesiredBlocklist(ctx.rules), {"main": ctx.edge}),
        ctx.state,
        ctx.clock,
        ctx.events,
        {"aws": "aws_region is missing.", "odd": "broken"},
        {"aws": "AWS WAF"},
    )

    results = sync()

    assert list(results) == ["aws", "odd", "main"]
    assert results["aws"].provider == "AWS WAF"
    assert results["aws"].error == "aws_region is missing."
    assert results["odd"].provider == "odd"
    assert [record.name for record in ctx.state.syncs()] == ["aws", "main", "odd"]
    event = ctx.events.events[0]
    assert isinstance(event, EdgeSynced)
    assert not event.succeeded()


def test_changes_and_records_nothing_on_a_dry_run(ctx: Context) -> None:
    ctx.edge.fail_on_read = None
    sync = SyncEdge(EdgeSync(DesiredBlocklist(ctx.rules), {"main": ctx.edge}), ctx.state, ctx.clock)

    results = sync(dry_run=True)

    assert results["main"].dry_run is True
    assert len(results["main"].to_add) == 1
    assert results["main"].held == ("9.9.9.9/32",)
    assert ctx.edge.cidrs() == ["9.9.9.9/32"]
    assert ctx.state.syncs() == []


def test_records_the_entries_applied_before_a_failure_and_none_when_unreadable(
    ctx: Context,
) -> None:
    ctx.rules.save(Rule.deny("1.1.1.8", Reason.MANUAL_BAN, ctx.clock.now()))
    ctx.edge.fail_on_apply = 2
    broken = FakeEdge()
    broken.fail_on_read = EdgeSyncFailed.unreachable("Fake")
    sync = SyncEdge(
        EdgeSync(DesiredBlocklist(ctx.rules), {"main": ctx.edge, "down": broken}),
        ctx.state,
        ctx.clock,
    )

    results = sync()

    assert not results["main"].succeeded()
    assert results["main"].held == ()
    assert results["down"].held is None
    assert ctx.state.syncs()[0].name == "down"
    assert ctx.state.syncs()[0].held is None
    assert ctx.state.syncs()[1].held == 0


# -- Python-only cases ---------------------------------------------------------


def test_keeps_the_unbuilt_result_of_a_provider_also_built(ctx: Context) -> None:
    sync = SyncEdge(
        EdgeSync(DesiredBlocklist(ctx.rules), {"main": ctx.edge}),
        ctx.state,
        ctx.clock,
        unbuilt={"main": "broken"},
    )

    assert sync()["main"].error == "broken"
    # The sync still ran, as PHP's $results += ... runs it before keeping the first.
    assert ctx.edge.cidrs() == ["1.1.1.7/32"]
