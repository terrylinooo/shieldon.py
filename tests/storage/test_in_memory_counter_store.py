"""InMemoryCounterStoreTest.php ahead of its stage: its own cases, and the
CounterStore contract cases (tests/Contracts, stage 4) run against this store.
"""

import hashlib
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.storage.in_memory_counter_store import InMemoryCounterStore


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock(1_700_000_000)


@pytest.fixture
def store(clock: FrozenClock) -> InMemoryCounterStore:
    return InMemoryCounterStore(clock)


def test_counts_up_from_zero(store: InMemoryCounterStore) -> None:
    assert store.get("a") == 0
    assert store.increment("a", 10) == 1
    assert store.increment("a", 10) == 2
    assert store.get("a") == 2
    assert store.get("b") == 0


def test_keeps_counters_apart(store: InMemoryCounterStore) -> None:
    store.increment("shieldon:frequency:60:192.0.2.1:1", 10)
    store.increment("shieldon:frequency:60:2001:db8::/64:1", 10)
    store.increment("shieldon:frequency:60:2001:db8::/64:1", 10)

    assert store.get("shieldon:frequency:60:192.0.2.1:1") == 1
    assert store.get("shieldon:frequency:60:2001:db8::/64:1") == 2


def test_keeps_long_keys_apart(store: InMemoryCounterStore) -> None:
    long = "k" * 300
    store.increment(long + "a", 10)
    store.increment(long + "b", 10)
    store.increment(long + "b", 10)

    assert store.get(long + "a") == 1
    assert store.get(long + "b") == 2


def test_expires_a_counter_ttl_seconds_after_it_was_created_not_after_its_last_hit(
    store: InMemoryCounterStore, clock: FrozenClock
) -> None:
    store.increment("a", 10)
    clock.advance(9)
    store.increment("a", 10)

    assert store.get("a") == 2

    clock.advance(1)

    assert store.get("a") == 0
    assert store.increment("a", 10) == 1
    assert store.get("a") == 1


def test_restarts_an_expired_counter_it_has_not_read(
    store: InMemoryCounterStore, clock: FrozenClock
) -> None:
    store.increment("a", 10)
    clock.advance(10)

    assert store.increment("a", 10) == 1


def test_forgets_a_counter(store: InMemoryCounterStore) -> None:
    store.increment("a", 10)
    store.forget("a")
    store.forget("missing")

    assert store.get("a") == 0
    assert store.increment("a", 10) == 1


def test_rejects_a_ttl_below_one_second(store: InMemoryCounterStore) -> None:
    with pytest.raises(ValueError, match=r"^The TTL must be at least one second, 0 given\.$"):
        store.increment("a", 0)
    with pytest.raises(ValueError, match="at least one second"):
        store.touch("p", "a", 0)


def test_orders_pool_members_by_arrival_and_keeps_their_place_while_active(
    store: InMemoryCounterStore,
) -> None:
    assert store.touch("p", "alice", 60) == 1
    assert store.touch("p", "bob", 60) == 2
    assert store.touch("p", "carol", 60) == 3
    assert store.touch("p", "alice", 60) == 1
    assert store.touch("p", "bob", 60) == 2
    assert store.touch("other", "carol", 60) == 1


def test_drops_members_that_were_idle_longer_than_the_ttl_and_moves_the_rest_up(
    store: InMemoryCounterStore, clock: FrozenClock
) -> None:
    store.touch("p", "alice", 60)
    clock.advance(30)
    store.touch("p", "bob", 60)
    clock.advance(31)

    assert store.touch("p", "bob", 60) == 1
    assert store.touch("p", "alice", 60) == 2
    assert store.touch("p", "bob", 60) == 1


def test_keeps_a_member_that_was_idle_exactly_the_ttl(
    store: InMemoryCounterStore, clock: FrozenClock
) -> None:
    store.touch("p", "alice", 60)
    store.touch("p", "bob", 60)
    clock.advance(60)

    assert store.touch("p", "bob", 60) == 2


def test_handles_numeric_and_arbitrary_member_names(store: InMemoryCounterStore) -> None:
    odd = "a:b/c d\0é{}"

    assert store.touch("p", "123", 60) == 1
    assert store.touch("p", odd, 60) == 2
    assert store.touch("p", "456", 60) == 3
    assert store.touch("p", "123", 60) == 1
    assert store.touch("p", odd, 60) == 2


def test_forgets_a_whole_pool_and_leaves_the_others(store: InMemoryCounterStore) -> None:
    store.touch("p", "alice", 60)
    store.touch("p", "bob", 60)
    store.touch("other", "carol", 60)
    store.forget_pool("p")
    store.forget_pool("missing")

    assert store.touch("p", "bob", 60) == 1
    assert store.touch("p", "alice", 60) == 2
    assert store.touch("other", "dave", 60) == 2


def test_forgets_a_pool_with_a_long_name(store: InMemoryCounterStore) -> None:
    long = "p" * 300
    store.touch(long, "alice", 60)
    store.forget_pool(long)

    assert store.touch(long, "bob", 60) == 1


def test_sweeps_expired_counters_and_idle_pool_members_to_bound_memory(
    store: InMemoryCounterStore, clock: FrozenClock
) -> None:
    store.touch("idle-pool", "someone", 5)

    for i in range(998):
        store.increment(f"key{i}", 5)

    clock.advance(10)
    store.increment("trigger", 5)  # the 1000th write (touch + 998 + this) sweeps

    assert list(store._counters) == ["trigger"]
    assert store._pools == {}
    assert store._pool_ttls == {}


def test_keeps_the_pool_members_that_are_still_active_when_it_sweeps(
    store: InMemoryCounterStore, clock: FrozenClock
) -> None:
    store.touch("pool", "old", 60)
    clock.advance(30)
    store.touch("pool", "recent", 60)

    for i in range(997):
        store.increment(f"key{i}", 5)

    clock.advance(40)
    store.increment("trigger", 5)  # the 1000th write sweeps

    assert list(store._pools) == ["pool"]
    assert list(store._pools["pool"]) == [hashlib.sha256(b"recent").hexdigest()]
    assert store.touch("pool", "recent", 60) == 1


def test_reads_the_system_clock_by_default() -> None:
    store = InMemoryCounterStore()

    assert store.increment("a", 60) == 1
    assert store.get("a") == 1


def test_counts_every_increment_made_by_threads_that_share_it(
    store: InMemoryCounterStore,
) -> None:
    # The ASGI adapter (asyncio.to_thread) and threaded WSGI servers share
    # one store between threads: no increment may be lost.
    threads, rounds = 8, 5000
    interval = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)

    def work() -> None:
        for i in range(rounds):
            store.increment("hits", 60)
            store.touch("pool", f"m{i % 50}", 60)

    try:
        with ThreadPoolExecutor(threads) as pool:
            for future in [pool.submit(work) for _ in range(threads)]:
                future.result()
    finally:
        sys.setswitchinterval(interval)

    assert store.get("hits") == threads * rounds
