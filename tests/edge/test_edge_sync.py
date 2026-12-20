"""EdgeSyncTest.php: reconciliation of the edge firewalls with the site's permanent bans."""

import sqlite3
from collections.abc import Callable
from datetime import timedelta
from unittest.mock import create_autospec

import pytest
from tests.fakes.fake_edge import FakeEdge

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.edge.desired_blocklist import DesiredBlocklist
from shieldon.edge.edge_safety import EdgeSafety
from shieldon.edge.edge_sync import EdgeSync
from shieldon.edge.edge_sync_failed import EdgeSyncFailed
from shieldon.edge.edge_sync_result import EdgeSyncResult
from shieldon.edge.invalid_edge_setting import InvalidEdgeSetting
from shieldon.enums.reason import Reason
from shieldon.enums.rule_type import RuleType
from shieldon.rules.rule import Rule
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock(1_765_000_000)


@pytest.fixture
def rules(clock: FrozenClock) -> InMemoryRuleRepository:
    return InMemoryRuleRepository(clock)


@pytest.fixture
def deny(rules: InMemoryRuleRepository, clock: FrozenClock) -> Callable[..., None]:
    def save(*ips: str) -> None:
        for i, ip in enumerate(ips):
            rules.save(Rule.deny(ip, Reason.MANUAL_BAN, clock.now() - timedelta(seconds=i + 1)))

    return save


def test_adds_what_is_missing_removes_what_should_not_be_there_and_keeps_the_rest(
    rules: InMemoryRuleRepository, deny: Callable[..., None]
) -> None:
    deny("1.1.1.1", "2.2.2.2", "3.3.3.3")
    edge = FakeEdge()
    edge.seed(["2.2.2.2", "7.7.7.7", "10.0.0.0/8"])

    result = EdgeSync(DesiredBlocklist(rules), {"main": edge}).run()["main"]

    assert sorted(edge.cidrs()) == ["1.1.1.1/32", "2.2.2.2/32", "3.3.3.3/32"]
    assert edge.batches == [
        {"add": [], "remove": ["7.7.7.7/32", "10.0.0.0/8"]},
        {"add": ["1.1.1.1/32", "3.3.3.3/32"], "remove": []},
    ]
    assert result.succeeded()
    assert result.name == "main"
    assert result.provider == "Fake"
    assert result.added == 2
    assert result.removed == 2
    assert result.unchanged == 1
    assert result.summary() == "main (Fake): 2 added, 2 removed, 1 unchanged"


def test_reports_the_difference_in_a_dry_run_and_changes_nothing(
    rules: InMemoryRuleRepository, deny: Callable[..., None]
) -> None:
    deny("1.1.1.1", "2.2.2.2", "10.1.1.1")
    edge = FakeEdge()
    edge.seed(["2.2.2.2", "7.7.7.7"])

    result = EdgeSync(DesiredBlocklist(rules, max_entries=1), {"main": edge}).run(dry_run=True)[
        "main"
    ]

    assert edge.batches == []
    assert edge.cidrs() == ["2.2.2.2/32", "7.7.7.7/32"]
    assert [e.cidr for e in result.to_add] == ["1.1.1.1/32"]
    assert [e.cidr for e in result.to_remove] == ["2.2.2.2/32", "7.7.7.7/32"]
    assert result.added == 0
    assert result.over_cap == 2
    assert result.summary() == (
        "main (Fake): dry run, would add 1 and remove 2, 0 unchanged; at most 2 over the cap"
    )


def test_applies_the_difference_in_batches_of_the_providers_size(
    rules: InMemoryRuleRepository, deny: Callable[..., None]
) -> None:
    deny("1.1.1.1", "1.1.1.2", "1.1.1.3", "1.1.1.4", "1.1.1.5")
    edge = FakeEdge(batch_size=2)
    edge.seed(["9.9.9.1", "9.9.9.2", "9.9.9.3"])

    result = EdgeSync(DesiredBlocklist(rules), {"main": edge}).run()["main"]

    assert [len(b["add"]) + len(b["remove"]) for b in edge.batches] == [2, 1, 2, 2, 1]
    assert result.added == 5
    assert result.removed == 3


def test_removes_the_items_a_provider_holds_twice_for_one_entry_in_batches_before_anything_else(
    rules: InMemoryRuleRepository, deny: Callable[..., None]
) -> None:
    deny("1.1.1.1", "2.2.2.2")
    edge = FakeEdge(batch_size=2)
    edge.seed(["1.1.1.1", "7.7.7.7"])
    edge.duplicates = ["dup-1", "dup-2", "dup-3"]
    sync = EdgeSync(DesiredBlocklist(rules), {"main": edge})

    dry = sync.run(dry_run=True)["main"]

    assert dry.duplicates == 3
    assert edge.batches == []
    assert dry.summary() == (
        "main (Fake): dry run, would add 1 and remove 1, 1 unchanged; 3 duplicate items"
    )

    result = sync.run()["main"]

    assert edge.batches == [
        {"add": [], "remove": [], "duplicates": ["dup-1", "dup-2"]},
        {"add": [], "remove": [], "duplicates": ["dup-3"]},
        {"add": [], "remove": ["7.7.7.7/32"]},
        {"add": ["2.2.2.2/32"], "remove": []},
    ]
    assert result.removed == 4
    assert result.summary() == "main (Fake): 1 added, 4 removed, 1 unchanged; 3 duplicate items"
    assert edge.duplicates == []
    assert sync.run()["main"].summary() == "main (Fake): 0 added, 0 removed, 2 unchanged"


def test_treats_a_batch_size_below_one_as_one(
    rules: InMemoryRuleRepository, deny: Callable[..., None]
) -> None:
    deny("1.1.1.1", "1.1.1.2")
    edge = FakeEdge(batch_size=0)

    EdgeSync(DesiredBlocklist(rules), {"main": edge}).run()

    assert len(edge.batches) == 2


def test_stops_a_provider_at_the_failed_batch_counts_what_was_applied_and_converges_next_run(
    rules: InMemoryRuleRepository, deny: Callable[..., None]
) -> None:
    deny("1.1.1.1", "1.1.1.2", "1.1.1.3")
    edge = FakeEdge(batch_size=1)
    edge.seed(["9.9.9.9"])
    edge.fail_on_apply = 3
    sync = EdgeSync(DesiredBlocklist(rules), {"main": edge})

    first = sync.run()["main"]

    assert not first.succeeded()
    assert first.removed == 1
    assert first.added == 1
    assert first.error == "RuntimeError"
    assert first.summary() == "main (Fake): 1 added, 1 removed, 0 unchanged; failed: RuntimeError"

    edge.fail_on_apply = None
    second = sync.run()["main"]

    assert second.succeeded()
    assert second.added == 2
    assert second.unchanged == 1
    assert sorted(edge.cidrs()) == ["1.1.1.1/32", "1.1.1.2/32", "1.1.1.3/32"]


def test_reports_a_provider_it_cannot_read_without_its_message_and_goes_on_with_the_others(
    rules: InMemoryRuleRepository, deny: Callable[..., None]
) -> None:
    deny("1.1.1.1")
    broken = FakeEdge()
    broken.fail_on_read = RuntimeError("read failed at https://secret.example/token")
    working = FakeEdge()

    results = EdgeSync(DesiredBlocklist(rules), {"broken": broken, "working": working}).run()

    assert results["broken"].error == "RuntimeError"
    assert results["broken"].to_add == ()
    assert results["working"].added == 1
    assert working.cidrs() == ["1.1.1.1/32"]


def test_pushes_nothing_when_the_bans_cannot_be_read() -> None:
    rules = create_autospec(InMemoryRuleRepository, instance=True)
    rules.edge_bans.side_effect = sqlite3.OperationalError("unable to open database at db.internal")
    edge = FakeEdge()
    edge.seed(["1.1.1.1"])

    result = EdgeSync(DesiredBlocklist(rules), {"main": edge}).run()["main"]

    assert result.error == "OperationalError"
    assert result.provider == "Fake"
    assert edge.cidrs() == ["1.1.1.1/32"]


def test_quotes_its_own_failures_in_full(
    rules: InMemoryRuleRepository, deny: Callable[..., None]
) -> None:
    deny("1.1.1.1")
    edge = FakeEdge()
    edge.fail_on_read = EdgeSyncFailed.unreachable("Fake", "network error")

    result = EdgeSync(DesiredBlocklist(rules), {"main": edge}).run()["main"]

    assert result.error == "Fake could not be reached (network error)."


def test_summarises_what_was_left_out(
    rules: InMemoryRuleRepository, deny: Callable[..., None]
) -> None:
    deny("1.1.1.1", "10.0.0.1", "8.8.8.8")
    sync = EdgeSync(
        DesiredBlocklist(rules, EdgeSafety(never_block=["8.8.8.8"])), {"main": FakeEdge()}
    )

    assert sync.run()["main"].summary() == (
        "main (Fake): 1 added, 0 removed, 0 unchanged; left out: 1 reserved, 1 never_block"
    )
    assert sync.names() == ["main"]


@pytest.mark.parametrize(
    "edges",
    [
        pytest.param({0: FakeEdge()}, id="list"),
        pytest.param({"": FakeEdge()}, id="empty"),
        pytest.param({"123": FakeEdge()}, id="a number PHP keys as an integer"),
    ],
)
def test_refuses_providers_without_a_name(edges: dict[object, FakeEdge]) -> None:
    with pytest.raises(
        InvalidEdgeSetting, match=r"^An edge provider's name must not be empty or a number\.$"
    ):
        EdgeSync(DesiredBlocklist(InMemoryRuleRepository()), edges)  # type: ignore[arg-type]


def test_has_a_result_that_succeeded_when_there_was_no_error() -> None:
    assert EdgeSyncResult("a", "A", False).succeeded()


def test_leaves_out_temporary_bans(rules: InMemoryRuleRepository, clock: FrozenClock) -> None:
    rules.save(
        Rule.temporary_deny(
            "1.1.1.1", Reason.SECONDLY_LIMIT, clock.now(), clock.now() + timedelta(hours=1)
        )
    )
    edge = FakeEdge()

    EdgeSync(DesiredBlocklist(rules), {"main": edge}).run()

    assert edge.cidrs() == []
    assert rules.count(RuleType.TEMPORARY_DENY) == 1


# -- Python-only cases ---------------------------------------------------------


def test_takes_a_name_that_php_keys_as_a_string() -> None:
    edges = {"01": FakeEdge(), "+1": FakeEdge(), "99999999999999999999": FakeEdge()}

    assert EdgeSync(DesiredBlocklist(InMemoryRuleRepository()), edges).names() == list(edges)


def test_names_an_unknown_provider_when_the_provider_name_cannot_be_read(
    rules: InMemoryRuleRepository,
) -> None:
    class Nameless:
        def provider(self) -> str:
            msg = "no name"
            raise RuntimeError(msg)

    result = EdgeSync(DesiredBlocklist(rules), {"x": Nameless()}).run()["x"]  # type: ignore[dict-item]

    assert result.provider == "unknown"
    assert result.error == "RuntimeError"
