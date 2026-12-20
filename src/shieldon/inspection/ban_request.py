"""The ban a deny verdict asks for."""

from dataclasses import dataclass
from typing import ClassVar, Self, final

from shieldon.actions.ban_ip import BanIp


@final
@dataclass(frozen=True, slots=True, init=False)
class BanRequest:
    """The ban a deny verdict asks for (``Verdict.deny(ban=...)``).

    The Firewall stores it through RequestedBans, so the stage that asks
    stays free of side effects and the panel's dry run may run it. A stage
    that asks for bans says so in its description
    (``StageDescription.bans``), so the order check can warn about the
    stages that can allow below it.

    A ban may wait for more than one such request (``waiting_for()``): with
    ``after`` above 1, RequestedBans counts the requests that asked for it,
    by client and reason, and stores the ban once ``after`` of them came
    within ``within`` seconds or so. Each of them is denied all the same.

    - ``seconds``: how long the ban lasts; None for good.
    - ``after``: how many requests asking for it, within ``within`` seconds,
      the ban waits for; 1 bans at the first.
    - ``within``: the window those requests are counted in, in seconds;
      None when ``after`` is 1.
    """

    # The most requests a ban may wait for.
    MAX_AFTER: ClassVar[int] = 100
    # The longest window those requests may be counted in: a day.
    MAX_WITHIN: ClassVar[int] = 86400

    seconds: int | None
    after: int
    within: int | None

    def __init__(self, seconds: int | None, after: int = 1, within: int | None = None) -> None:
        """Raise ValueError when ``seconds``, ``after`` or ``within`` is out of range."""
        if seconds is not None and (seconds < 1 or seconds > BanIp.MAX_SECONDS):
            msg = (
                f"A ban must last between 1 and {BanIp.MAX_SECONDS} seconds (None for good), "
                f"{seconds} given."
            )
            raise ValueError(msg)

        if after < 1 or after > self.MAX_AFTER:
            msg = f"A ban may wait for between 1 and {self.MAX_AFTER} requests, {after} given."
            raise ValueError(msg)

        if after > 1 and (within is None or within < 1 or within > self.MAX_WITHIN):
            msg = (
                f"A ban that waits for {after} requests needs a window of between 1 and "
                f"{self.MAX_WITHIN} seconds, {'none' if within is None else within} given."
            )
            raise ValueError(msg)

        object.__setattr__(self, "seconds", seconds)
        object.__setattr__(self, "after", after)
        object.__setattr__(self, "within", within if after > 1 else None)

    @classmethod
    def for_good(cls) -> Self:
        return cls(None)

    @classmethod
    def for_seconds(cls, seconds: int) -> Self:
        """PHP's ``BanRequest::for()``. Raise ValueError when ``seconds`` is out of range."""
        return cls(seconds)

    def waiting_for(self, after: int, within: int) -> "BanRequest":
        """This ban, stored only at the ``after``-th request asking for it in ``within`` seconds.

        Raise ValueError when ``after`` or ``within`` is out of range.
        """
        return BanRequest(self.seconds, after, within)
