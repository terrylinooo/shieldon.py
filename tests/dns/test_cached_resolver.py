import re

import pytest
from tests.fakes.array_cache import ArrayCache
from tests.fakes.fake_resolver import FakeResolver

from shieldon.dns.cached_resolver import CachedResolver


@pytest.fixture
def inner() -> FakeResolver:
    return FakeResolver(
        {"192.0.2.1": "host.example.com"}, {"host.example.com": ["192.0.2.1", "2001:db8::1"]}
    )


@pytest.fixture
def cache() -> ArrayCache:
    return ArrayCache()


@pytest.fixture
def resolver(inner: FakeResolver, cache: ArrayCache) -> CachedResolver:
    return CachedResolver(inner, cache, ttl=600)


def test_asks_the_inner_resolver_once_per_address_and_hostname(
    inner: FakeResolver, cache: ArrayCache, resolver: CachedResolver
) -> None:
    for _ in range(3):
        assert resolver.hostname("192.0.2.1") == "host.example.com"
        assert resolver.addresses("host.example.com") == ["192.0.2.1", "2001:db8::1"]

    assert inner.lookups == ["ptr 192.0.2.1", "addr host.example.com"]
    assert set(cache.ttls.values()) == {600}


def test_caches_negative_answers_too(inner: FakeResolver, resolver: CachedResolver) -> None:
    resolver.hostname("192.0.2.9")
    resolver.addresses("nowhere.example.com")

    assert resolver.hostname("192.0.2.9") is None
    assert resolver.addresses("nowhere.example.com") == []
    assert len(inner.lookups) == 2


def test_keeps_negative_answers_for_the_shorter_negative_ttl(
    inner: FakeResolver, cache: ArrayCache
) -> None:
    resolver = CachedResolver(inner, cache, ttl=600, negative_ttl=30)

    resolver.hostname("192.0.2.1")
    resolver.hostname("192.0.2.9")
    resolver.addresses("nowhere.example.com")

    assert list(cache.ttls.values()) == [600, 30, 30]


@pytest.mark.parametrize(("ttl", "negative_ttl"), [(0, 300), (600, 0)])
def test_rejects_a_ttl_below_one_second(
    inner: FakeResolver, cache: ArrayCache, ttl: int, negative_ttl: int
) -> None:
    with pytest.raises(ValueError, match="at least one second"):
        CachedResolver(inner, cache, ttl=ttl, negative_ttl=negative_ttl)


def test_uses_cache_safe_keys_for_ipv6_addresses(
    cache: ArrayCache, resolver: CachedResolver
) -> None:
    resolver.hostname("2001:db8::1")

    for key in cache.values:
        assert re.fullmatch(r"[A-Za-z0-9_.]+", key)


def test_ignores_corrupt_cache_entries(
    inner: FakeResolver, cache: ArrayCache, resolver: CachedResolver
) -> None:
    resolver.addresses("host.example.com")
    key = next(iter(cache.values))
    cache.values[key] = {"a": 1}

    assert resolver.addresses("host.example.com") == ["192.0.2.1", "2001:db8::1"]
    assert len(inner.lookups) == 2


def test_reads_a_list_back_as_a_cache_that_serialises_may_give_it(
    inner: FakeResolver, cache: ArrayCache, resolver: CachedResolver
) -> None:
    resolver.addresses("host.example.com")
    key = next(iter(cache.values))
    cache.values[key] = ("192.0.2.1",)

    assert resolver.addresses("Host.Example.COM.") == ["192.0.2.1"]
    assert len(inner.lookups) == 1
