"""The CounterStore contract (tests/Contracts/CounterStoreContract.php).

Run against every store.

A test class inherits it and provides two fixtures: ``store`` (the
CounterStore) and ``clock``, the FrozenClock the store reads.
"""

import pytest

from shieldon.alerts.alert_throttle import AlertThrottle
from shieldon.clock.frozen_clock import FrozenClock
from shieldon.contracts.counter_store import CounterStore
from shieldon.enums.alert_kind import AlertKind


class CounterStoreContract:
    def test_counts_up_from_zero(self, store: CounterStore) -> None:
        assert store.get("a") == 0
        assert store.increment("a", 10) == 1
        assert store.increment("a", 10) == 2
        assert store.get("a") == 2
        assert store.get("b") == 0

    def test_keeps_counters_apart(self, store: CounterStore) -> None:
        store.increment("shieldon:frequency:60:192.0.2.1:1", 10)
        store.increment("shieldon:frequency:60:2001:db8::/64:1", 10)
        store.increment("shieldon:frequency:60:2001:db8::/64:1", 10)

        assert store.get("shieldon:frequency:60:192.0.2.1:1") == 1
        assert store.get("shieldon:frequency:60:2001:db8::/64:1") == 2

    def test_keeps_long_keys_apart(self, store: CounterStore) -> None:
        long = "k" * 300
        store.increment(long + "a", 10)
        store.increment(long + "b", 10)
        store.increment(long + "b", 10)

        assert store.get(long + "a") == 1
        assert store.get(long + "b") == 2

    def test_expires_a_counter_ttl_seconds_after_it_was_created_not_after_its_last_hit(
        self, store: CounterStore, clock: FrozenClock
    ) -> None:
        store.increment("a", 10)
        clock.advance(9)
        store.increment("a", 10)

        assert store.get("a") == 2

        clock.advance(1)

        assert store.get("a") == 0
        assert store.increment("a", 10) == 1
        assert store.get("a") == 1

    def test_forgets_a_counter(self, store: CounterStore) -> None:
        store.increment("a", 10)
        store.forget("a")
        store.forget("missing")

        assert store.get("a") == 0
        assert store.increment("a", 10) == 1

    @pytest.mark.parametrize("method", ["increment", "touch"])
    def test_rejects_a_ttl_below_one_second(self, store: CounterStore, method: str) -> None:
        with pytest.raises(ValueError, match=r"^The TTL must be at least one second, 0 given\.$"):
            store.increment("a", 0) if method == "increment" else store.touch("p", "a", 0)

    def test_orders_pool_members_by_arrival_and_keeps_their_place_while_active(
        self, store: CounterStore
    ) -> None:
        assert store.touch("p", "alice", 60) == 1
        assert store.touch("p", "bob", 60) == 2
        assert store.touch("p", "carol", 60) == 3
        assert store.touch("p", "alice", 60) == 1
        assert store.touch("p", "bob", 60) == 2
        assert store.touch("other", "carol", 60) == 1

    def test_drops_members_that_were_idle_longer_than_the_ttl_and_moves_the_rest_up(
        self, store: CounterStore, clock: FrozenClock
    ) -> None:
        store.touch("p", "alice", 60)
        clock.advance(30)
        store.touch("p", "bob", 60)
        clock.advance(31)

        assert store.touch("p", "bob", 60) == 1
        assert store.touch("p", "alice", 60) == 2
        assert store.touch("p", "bob", 60) == 1

    def test_keeps_a_member_that_was_idle_exactly_the_ttl(
        self, store: CounterStore, clock: FrozenClock
    ) -> None:
        store.touch("p", "alice", 60)
        store.touch("p", "bob", 60)
        clock.advance(60)

        assert store.touch("p", "bob", 60) == 2

    def test_handles_numeric_and_arbitrary_member_names(self, store: CounterStore) -> None:
        odd = "a:b/c d\0é{}"

        assert store.touch("p", "123", 60) == 1
        assert store.touch("p", odd, 60) == 2
        assert store.touch("p", "456", 60) == 3
        assert store.touch("p", "123", 60) == 1
        assert store.touch("p", odd, 60) == 2

    def test_forgets_a_whole_pool_and_leaves_the_others(self, store: CounterStore) -> None:
        store.touch("p", "alice", 60)
        store.touch("p", "bob", 60)
        store.touch("other", "carol", 60)
        store.forget_pool("p")
        store.forget_pool("missing")

        assert store.touch("p", "bob", 60) == 1
        assert store.touch("p", "alice", 60) == 2
        assert store.touch("other", "dave", 60) == 2

    # AlertThrottle's guarantees rest on increment() counting from 1 on
    # this store: one first alert per window, each summary claimed once.
    def test_backs_alert_throttle_one_first_alert_per_window_one_summary(
        self, store: CounterStore, clock: FrozenClock
    ) -> None:
        worker = AlertThrottle(store, clock, window=600)
        other = AlertThrottle(store, clock, window=600)

        assert worker.hit(AlertKind.BAN_ESCALATED).send
        assert not other.hit(AlertKind.BAN_ESCALATED).send
        assert not worker.hit(AlertKind.BAN_ESCALATED).send
        assert other.due([AlertKind.BAN_ESCALATED]) == []

        clock.advance(600)
        due = other.due([AlertKind.BAN_ESCALATED, AlertKind.TEMPORARY_BAN])

        assert [(summary.kind, summary.count) for summary in due] == [(AlertKind.BAN_ESCALATED, 2)]
        assert worker.due([AlertKind.BAN_ESCALATED]) == []

        following = worker.hit(AlertKind.BAN_ESCALATED)

        assert following.send
        assert following.summary is None
        assert not other.hit(AlertKind.BAN_ESCALATED).send

    def test_forgets_a_pool_with_a_long_name(self, store: CounterStore) -> None:
        long = "p" * 300
        store.touch(long, "alice", 60)
        store.forget_pool(long)

        assert store.touch(long, "bob", 60) == 1
