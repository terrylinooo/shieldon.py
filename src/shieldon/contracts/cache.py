"""A key-value cache with expiry (the part of PSR-16 Shieldon uses)."""

from typing import Protocol


class Cache(Protocol):
    """A key-value cache with expiry: the methods of PSR-16's CacheInterface Shieldon calls.

    Keys are up to 64 characters of ``[A-Za-z0-9_.]``, which every cache
    accepts. Values are strings, integers, and lists and str-keyed dicts of
    those (``CacheCounterStore`` keeps a pool as a dict); a cache that
    serialises them must give back equal values. ``ttl`` is in seconds; None
    keeps the value as long as the cache likes. A cache may evict any entry
    early: a miss returns ``default``.
    """

    def get(self, key: str, default: object = None) -> object: ...

    def set(self, key: str, value: object, ttl: int | None = None) -> bool: ...

    def delete(self, key: str) -> bool: ...

    def has(self, key: str) -> bool: ...
