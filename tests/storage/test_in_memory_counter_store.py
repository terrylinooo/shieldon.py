"""InMemoryCounterStoreTest.php: the CounterStore contract and the store's own cases."""

import hashlib
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest
from tests.contracts.counter_store_contract import CounterStoreContract

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.storage.in_memory_counter_store import InMemoryCounterStore


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock(1_700_000_000)


@pytest.fixture
def store(clock: FrozenClock) -> InMemoryCounterStore:
    return InMemoryCounterStore(clock)


class TestInMemoryCounterStore(CounterStoreContract):
    pass


def test_restarts_an_expired_counter_it_has_not_read(
    store: InMemoryCounterStore, clock: FrozenClock
) -> None:
    store.increment("a", 10)
    clock.advance(10)

    assert store.increment("a", 10) == 1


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
