"""Where the admin panel's rate-limit counters are kept."""

from typing import Protocol


class LimitStore(Protocol):
    """Where the admin panel's rate-limit counters are kept.

    A counter counts hits within a window that opens at its first hit and
    lasts ``decay`` seconds (Laravel's RateLimiter). Keys are SHA-256 hex
    digests (``RateLimiter``), never an address or a username in clear.
    Times are Unix timestamps. Every server process of one panel must
    share the store, or each counts only its own share.
    """

    def hit(self, key: str, decay: int, now: int) -> int:
        """Count one more hit; the hits in the window, this one counted.

        A counter missing, or whose window ended by ``now``, starts again
        at one, with a window ending ``decay`` seconds after ``now``.
        """
        ...

    def read(self, key: str, now: int) -> tuple[int, int] | None:
        """The hits and the end of the window; None when there is none or it ended by ``now``."""
        ...

    def clear(self, key: str) -> None: ...
