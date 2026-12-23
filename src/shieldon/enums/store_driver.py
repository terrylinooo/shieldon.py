"""Where the configuration keeps the counters or the panel's sessions."""

from enum import StrEnum


class StoreDriver(StrEnum):
    """Where the configuration keeps the counters or the panel's sessions.

    ``counters.driver`` and ``panel.sessions.driver``: in the configured
    database's tables (``DATABASE``), in a cache the application gives
    (``CACHE``, such as a Redis adapter), or in the process (``MEMORY``).
    """

    DATABASE = "database"
    CACHE = "cache"
    MEMORY = "memory"
