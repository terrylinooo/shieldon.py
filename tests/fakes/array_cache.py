"""A minimal cache that records the TTLs it was given."""

from typing import final


@final
class ArrayCache:
    """A minimal ``Cache`` that records the TTLs it was given."""

    def __init__(self) -> None:
        self.values: dict[str, object] = {}
        self.ttls: dict[str, int | None] = {}

    def get(self, key: str, default: object = None) -> object:
        return self.values.get(key, default)

    def set(self, key: str, value: object, ttl: int | None = None) -> bool:
        self.values[key] = value
        self.ttls[key] = ttl
        return True

    def delete(self, key: str) -> bool:
        self.values.pop(key, None)
        self.ttls.pop(key, None)
        return True

    def has(self, key: str) -> bool:
        return key in self.values
