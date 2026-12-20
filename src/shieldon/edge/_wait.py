"""The default wait of the edge drivers (internal)."""

import time
from collections.abc import Callable

# Waits the given milliseconds.
type Pause = Callable[[int], object]


def sleep_millis(millis: int) -> None:
    """PHP's ``usleep($millis * 1000)``."""
    time.sleep(millis / 1000)
