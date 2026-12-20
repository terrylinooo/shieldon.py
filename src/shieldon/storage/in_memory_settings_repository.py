"""A SettingsRepository that lives in the current process."""

import threading
from collections.abc import Mapping
from typing import final

from shieldon.storage.setting_values import SettingValues


@final
class InMemorySettingsRepository:
    """A ``SettingsRepository`` that lives in the current process. Meant for tests.

    Values are kept as JSON, like every other store, so they read back
    exactly as a database would return them. Every method holds a lock, so
    the threads of one process can share it.
    """

    def __init__(self) -> None:
        # JSON values by key.
        self._values: dict[str, str] = {}
        self._lock = threading.Lock()

    def all(self) -> dict[str, object]:
        with self._lock:
            return {key: SettingValues.decode(self._values[key]) for key in sorted(self._values)}

    def get(self, key: str, default: object = None) -> object:
        SettingValues.check_key(key)

        with self._lock:
            return SettingValues.decode(self._values[key]) if key in self._values else default

    def put(self, values: Mapping[str, object]) -> None:
        encoded = SettingValues.encode_all(values)

        with self._lock:
            self._values.update(encoded)

    def forget(self, *keys: str) -> None:
        checked = [SettingValues.check_key(key) for key in keys]

        with self._lock:
            for key in checked:
                self._values.pop(key, None)
