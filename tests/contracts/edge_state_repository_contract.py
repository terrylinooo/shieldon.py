"""The EdgeStateRepository contract (tests/Contracts/EdgeStateRepositoryContract.php).

Run against every store. A test class inherits it and provides the
fixture ``edge_state`` (the EdgeStateRepository).
"""

from datetime import timedelta

import pytest

from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.edge_state_repository import EdgeStateRepository
from shieldon.edge.edge_sync_record import EdgeSyncRecord
from shieldon.edge.edge_sync_result import EdgeSyncResult


def result(held: list[str] | None = None, error: str | None = None) -> EdgeSyncResult:
    """A cloudflare run that held ``held`` or failed with ``error``."""
    return EdgeSyncResult("cloudflare", "Cloudflare", False, error=error, held=held)


class EdgeStateRepositoryContract:
    def test_starts_empty(self, edge_state: EdgeStateRepository) -> None:
        assert edge_state.syncs() == []
        assert edge_state.holders(["192.0.2.1/32"]) == {}

    def test_keeps_the_last_run_of_each_provider_by_name(
        self, edge_state: EdgeStateRepository
    ) -> None:
        at = Timestamp.at(1_700_000_000)
        later = at + timedelta(seconds=60)
        edge_state.record(EdgeSyncResult("cloudflare", "Cloudflare", False, added=9, held=[]), at)
        edge_state.record(
            EdgeSyncResult(
                "cloudflare",
                "Cloudflare",
                False,
                added=2,
                removed=1,
                unchanged=40,
                excluded={"reserved": 1, "allowed": 2},
                over_cap=3,
                duplicates=4,
                held=["198.51.100.7/32", "2001:db8::/48"],
            ),
            later,
        )
        edge_state.record(
            EdgeSyncResult("aws", "AWS WAF", False, error="AWS WAF could not be reached."), at
        )

        syncs = edge_state.syncs()

        assert syncs == [
            EdgeSyncRecord("aws", "AWS WAF", at, error="AWS WAF could not be reached."),
            EdgeSyncRecord(
                "cloudflare",
                "Cloudflare",
                later,
                2,
                1,
                40,
                4,
                {"allowed": 2, "reserved": 1},
                3,
                None,
                2,
            ),
        ]
        assert list(syncs[1].excluded) == ["allowed", "reserved"]

    def test_does_not_record_a_dry_run(self, edge_state: EdgeStateRepository) -> None:
        edge_state.record(
            EdgeSyncResult("cloudflare", "Cloudflare", True, held=["198.51.100.7/32"]),
            Timestamp.at(1),
        )

        assert edge_state.syncs() == []
        assert edge_state.holders(["198.51.100.7/32"]) == {}

    def test_tells_which_providers_hold_each_entry(self, edge_state: EdgeStateRepository) -> None:
        at = Timestamp.at(1_700_000_000)
        edge_state.record(
            EdgeSyncResult(
                "cloudflare", "Cloudflare", False, held=["198.51.100.7/32", "203.0.113.0/24"]
            ),
            at,
        )
        edge_state.record(EdgeSyncResult("aws", "AWS WAF", False, held=["198.51.100.7/32"]), at)

        holders = edge_state.holders(
            ["203.0.113.0/24", "198.51.100.7/32", "192.0.2.1/32", "198.51.100.7/32"]
        )

        assert holders == {
            "198.51.100.7/32": ["aws", "cloudflare"],
            "203.0.113.0/24": ["cloudflare"],
        }
        assert list(holders) == ["198.51.100.7/32", "203.0.113.0/24"]
        assert edge_state.holders([]) == {}

    def test_replaces_the_entries_a_provider_holds_with_those_of_its_last_run(
        self, edge_state: EdgeStateRepository
    ) -> None:
        at = Timestamp.at(1_700_000_000)
        edge_state.record(result(held=["198.51.100.7/32", "198.51.100.8/32"]), at)
        edge_state.record(result(held=["198.51.100.8/32", "198.51.100.9/32"]), at)

        assert edge_state.holders(["198.51.100.7/32", "198.51.100.8/32", "198.51.100.9/32"]) == {
            "198.51.100.8/32": ["cloudflare"],
            "198.51.100.9/32": ["cloudflare"],
        }

    def test_keeps_the_entries_known_before_when_a_run_could_not_read_the_list(
        self, edge_state: EdgeStateRepository
    ) -> None:
        at = Timestamp.at(1_700_000_000)
        edge_state.record(result(held=["198.51.100.7/32"]), at)
        edge_state.record(result(error="down"), at)

        assert edge_state.holders(["198.51.100.7/32"]) == {"198.51.100.7/32": ["cloudflare"]}
        assert edge_state.syncs()[0].held is None
        assert not edge_state.syncs()[0].succeeded()

    def test_holds_more_entries_than_one_statement_takes(
        self, edge_state: EdgeStateRepository
    ) -> None:
        held = [f"198.51.{i // 250}.{i % 250}/32" for i in range(1200)]
        edge_state.record(result(held=held), Timestamp.at(1))

        assert len(edge_state.holders(held)) == 1200
        assert edge_state.syncs()[0].held == 1200

        edge_state.record(result(held=held[600:]), Timestamp.at(2))

        assert len(edge_state.holders(held)) == 600

    def test_pages_through_the_entries_a_provider_holds_with_a_search(
        self, edge_state: EdgeStateRepository
    ) -> None:
        at = Timestamp.at(1_700_000_000)
        edge_state.record(
            result(held=["198.51.100.9/32", "198.51.100.7/32", "198.51.100.8/32", "2001:db8::/48"]),
            at,
        )
        edge_state.record(EdgeSyncResult("aws", "AWS WAF", False, held=["198.51.100.7/32"]), at)

        assert edge_state.entries("cloudflare") == [
            "198.51.100.7/32",
            "198.51.100.8/32",
            "198.51.100.9/32",
            "2001:db8::/48",
        ]
        assert edge_state.count_entries("cloudflare") == 4
        assert edge_state.entries("cloudflare", "", 2, 1) == ["198.51.100.8/32", "198.51.100.9/32"]
        assert edge_state.entries("cloudflare", " 198.51 ", 2) == [
            "198.51.100.7/32",
            "198.51.100.8/32",
        ]
        assert edge_state.count_entries("cloudflare", "198.51") == 3
        assert edge_state.entries("cloudflare", "2001:DB8") == ["2001:db8::/48"]
        assert edge_state.entries("cloudflare", " 2001:0DB8:0:0:: ") == ["2001:db8::/48"]
        assert edge_state.entries("cloudflare", "%") == []
        assert edge_state.count_entries("cloudflare", "_") == 0
        assert edge_state.entries("aws") == ["198.51.100.7/32"]
        assert edge_state.entries("google") == []
        assert edge_state.count_entries("google") == 0

    def test_forgets_the_providers_no_longer_configured(
        self, edge_state: EdgeStateRepository
    ) -> None:
        at = Timestamp.at(1_700_000_000)
        edge_state.record(result(held=["198.51.100.7/32"]), at)
        edge_state.record(EdgeSyncResult("aws", "AWS WAF", False, held=["198.51.100.7/32"]), at)

        edge_state.keep_only(["aws", "google"])

        assert [record.name for record in edge_state.syncs()] == ["aws"]
        assert edge_state.holders(["198.51.100.7/32"]) == {"198.51.100.7/32": ["aws"]}

        edge_state.keep_only([])

        assert edge_state.syncs() == []
        assert edge_state.holders(["198.51.100.7/32"]) == {}

    @pytest.mark.parametrize("name", ["", "n" * 65])
    def test_refuses_a_name_it_cannot_keep(
        self, edge_state: EdgeStateRepository, name: str
    ) -> None:
        with pytest.raises(ValueError, match="name must be 1 to 64 bytes long"):
            edge_state.record(EdgeSyncResult(name, "Cloudflare", False), Timestamp.at(1))
