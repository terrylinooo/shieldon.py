"""The SettingsRepository contract (tests/Contracts/SettingsRepositoryContract.php).

Run against every store. A test class inherits it and provides the
fixture ``settings`` (the SettingsRepository).
"""

import sys

import pytest

from shieldon.contracts.settings_repository import SettingsRepository


def _nested_too_deeply() -> object:
    value: object = "leaf"
    for _ in range(33):
        value = [value]
    return value


INVALID: dict[str, object] = {
    "an object": object(),
    "infinity": float("inf"),
    "not a number": float("nan"),
    "invalid UTF-8": "\udcc3(",
    "a nested object": {"list": [object()]},
    "a resource": sys.stdout,
    "nested too deeply": _nested_too_deeply(),
    # Python only: values that would not read back as written.
    "a tuple": (1, 2),
    "a dict with an int key": {1: "a"},
    "bytes": b"raw",
}


class SettingsRepositoryContract:
    def test_starts_empty(self, settings: SettingsRepository) -> None:
        assert settings.all() == {}
        assert settings.get("missing") is None
        assert settings.get("missing", "fallback") == "fallback"

    def test_reads_every_value_back_exactly_as_written(self, settings: SettingsRepository) -> None:
        values: dict[str, object] = {
            "filters.frequency.per_minute": 60,
            "ratio": 1.0,
            "half": 0.5,
            "enabled": False,
            "nothing": None,
            "name": 'Shieldon 防火牆 "quoted" \\ /slashes/',
            "list": ["192.0.2.1", "2001:db8::/32"],
            "map": {"nested": {"deep": True, "count": 3}, "empty": []},
        }

        settings.put(values)

        for key, value in values.items():
            read = settings.get(key, "default")
            assert read == value
            assert type(read) is type(value)

        assert settings.all() == values
        assert list(settings.all()) == sorted(values)
        assert type(settings.get("ratio")) is float

    def test_tells_a_stored_null_from_a_missing_key(self, settings: SettingsRepository) -> None:
        settings.put({"nothing": None})

        assert settings.get("nothing", "default") is None
        assert settings.all() == {"nothing": None}

    def test_overwrites_and_sorts_keys_by_byte_order(self, settings: SettingsRepository) -> None:
        settings.put({"b": 1, "B": 2, "a.b": 3, "a_b": 4})
        settings.put({"b": "changed"})

        assert list(settings.all().items()) == [("B", 2), ("a.b", 3), ("a_b", 4), ("b", "changed")]

    def test_forgets_keys(self, settings: SettingsRepository) -> None:
        settings.put({"a": 1, "b": 2, "c": 3})
        settings.forget("a", "c", "missing")
        settings.forget()

        assert settings.all() == {"b": 2}

    def test_accepts_an_empty_put(self, settings: SettingsRepository) -> None:
        settings.put({})

        assert settings.all() == {}

    @pytest.mark.parametrize("key", ["", "1abc", "abc\n", "with space", "semi;colon", "k" * 192])
    def test_rejects_an_invalid_key(self, settings: SettingsRepository, key: str) -> None:
        with pytest.raises(ValueError, match="A setting key must be a letter"):
            settings.get(key)

    def test_forgets_nothing_when_one_key_is_invalid(self, settings: SettingsRepository) -> None:
        settings.put({"ok": 1})

        with pytest.raises(ValueError, match='"not ok" given'):
            settings.forget("ok", "not ok")

        assert settings.all() == {"ok": 1}

    @pytest.mark.parametrize("invalid", INVALID.values(), ids=INVALID.keys())
    def test_writes_nothing_when_one_value_is_invalid(
        self, settings: SettingsRepository, invalid: object
    ) -> None:
        with pytest.raises(ValueError, match='Setting "invalid"'):
            settings.put({"valid": 1, "invalid": invalid})

        assert settings.all() == {}

    def test_writes_nothing_when_one_key_is_invalid(self, settings: SettingsRepository) -> None:
        with pytest.raises(ValueError, match="A setting key must be a letter"):
            settings.put({"valid": 1, "not valid": 2})

        assert settings.all() == {}
