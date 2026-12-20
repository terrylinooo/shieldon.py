"""SimpleCacheCounterStoreTest.php, on CacheCounterStore."""

import re

import pytest
from tests.contracts.counter_store_contract import CounterStoreContract
from tests.fakes.array_cache import ArrayCache

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.storage.cache.cache_counter_store import CacheCounterStore


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock(1_700_000_000)


@pytest.fixture
def cache() -> ArrayCache:
    return ArrayCache()


@pytest.fixture
def store(cache: ArrayCache, clock: FrozenClock) -> CacheCounterStore:
    return CacheCounterStore(cache, clock)


# ArrayCache never expires entries, so these also prove the store checks
# expiry itself instead of trusting the cache to drop entries on time.
class TestCacheCounterStore(CounterStoreContract):
    pass


def test_uses_keys_every_cache_accepts(store: CacheCounterStore, cache: ArrayCache) -> None:
    store.increment("shieldon:frequency:60:2001:db8::/64:{weird}@(key)", 10)
    store.touch("p" * 500, "member", 60)

    assert len(cache.values) == 2
    for key in cache.values:
        assert len(key) <= 64
        assert re.fullmatch(r"[A-Za-z0-9_.]+", key)


def test_keeps_pool_members_as_hashes_so_session_ids_never_reach_the_cache(
    store: CacheCounterStore, cache: ArrayCache
) -> None:
    store.touch("online", "session-id-1234", 60)

    assert "session-id-1234" not in repr(cache.values)
    assert store.touch("online", "session-id-1234", 60) == 1


def test_gives_each_counter_the_rest_of_its_window_as_the_cache_ttl(
    store: CacheCounterStore, cache: ArrayCache, clock: FrozenClock
) -> None:
    store.increment("a", 60)
    clock.advance(45)
    store.increment("a", 60)

    assert list(cache.ttls.values()) == [15]


@pytest.mark.parametrize("garbage", ["garbage", [1], [True, 1_700_000_060], (1, "x"), None])
def test_treats_a_corrupt_entry_as_missing(
    store: CacheCounterStore, cache: ArrayCache, garbage: object
) -> None:
    store.increment("a", 60)
    key = next(iter(cache.values))
    cache.values[key] = garbage

    assert store.get("a") == 0
    assert store.increment("a", 60) == 1


def test_treats_a_corrupt_pool_as_empty(store: CacheCounterStore, cache: ArrayCache) -> None:
    store.touch("p", "alice", 60)
    key = next(iter(cache.values))
    cache.values[key] = "garbage"

    assert store.touch("p", "bob", 60) == 1


@pytest.mark.parametrize("prefix", ["a:b", "a/b", "app\n", "p" * 17])
def test_rejects_a_prefix_that_could_break_cache_keys(prefix: str) -> None:
    with pytest.raises(ValueError, match=r"^The cache key prefix must be up to 16"):
        CacheCounterStore(ArrayCache(), prefix=prefix)


def test_reads_the_system_clock_by_default() -> None:
    store = CacheCounterStore(ArrayCache(), prefix="")

    assert store.increment("a", 60) == 1
    assert store.get("a") == 1


def test_hashes_a_key_or_member_holding_a_lone_surrogate(store: CacheCounterStore) -> None:
    assert store.increment("k\ud800", 60) == 1
    assert store.get("k\ud800") == 1
    assert store.touch("p\ud800", "m\ud800", 60) == 1
    assert store.touch("p\ud800", "m\udcff", 60) == 2
